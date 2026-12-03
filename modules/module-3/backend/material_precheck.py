"""3.2.3 tender-to-enterprise-material precheck, independent of draft files."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

DOMAINS = {
    'personnel': r'项目负责人|项目经理|技术负责人|人员|团队|职称|学历|建造师|工程师|员工',
    'performance': r'业绩|类似项目|合同|项目经验|案例|独立承担',
    'duration': r'工期|服务期|交付期|完成期限|建设周期|履约期限',
    'qualification': r'营业执照|法人|注册|资质|许可证|准入|认证|财务|纳税|社保|信用|失信|资格',
}
AI_PROMPT = '''你是招标符合性初审员。每条招标条件对照给出的企业材料，拆出具体子条件并引用材料原句。只输出JSON对象：{"items":[{"id":"检查ID","suggestion":"supported|not_met|insufficient|not_applicable","reason":"理由","subchecks":[{"name":"子条件","expected":"门槛","actual":"材料值或空","result":"supported|not_met|insufficient","evidence_id":"所给材料ID或空","quote":"材料逐字短引文或空"}]}]}。每个输入ID恰有一个输出。仅有材料标题、承诺、OCR不明、主体不清时判insufficient；只有明确相反证据才判not_met。否决条件不得因为没发现违规文字而判supported。不得宣称证书真实有效。'''


def domain_of(text):
    return next((name for name, pattern in DOMAINS.items() if re.search(pattern, text)), None)


def validate_ai(check, answer):
    allowed = {'supported', 'not_met', 'insufficient', 'not_applicable'}
    refs = {row['id']: row for row in check['bid_evidence']['material_refs']}
    if not isinstance(answer, dict) or answer.get('suggestion') not in allowed or not isinstance(answer.get('subchecks'), list):
        return None
    subchecks = []
    for row in answer['subchecks'][:8]:
        if not isinstance(row, dict) or row.get('result') not in allowed - {'not_applicable'}:
            return None
        evidence_id, quote = str(row.get('evidence_id') or ''), str(row.get('quote') or '').strip()
        if evidence_id and evidence_id not in refs:
            return None
        if quote and (not evidence_id or compact(quote) not in compact(refs[evidence_id]['excerpt'])):
            return None
        if row['result'] != 'insufficient' and not (evidence_id and quote):
            return None
        subchecks.append({key: str(row.get(key) or '')[:500] for key in
                          ('name', 'expected', 'actual', 'evidence_id', 'quote')} | {'result': row['result']})
    if answer['suggestion'] in ('supported', 'not_met') and not subchecks:
        return None
    if answer['suggestion'] == 'supported' and any(x['result'] != 'supported' for x in subchecks):
        return None
    if check['type'] == 'rejection' and answer['suggestion'] == 'supported':
        return None
    return {'suggestion': answer['suggestion'], 'reason': str(answer.get('reason') or '')[:700],
            'subchecks': subchecks, 'source': 'AI初审，待人工确认'}


def ai_review(checks, business):
    sys.path.insert(0, str(business / '03_AGENT/local_service_document_01'))
    from local_tool_model_connect_01 import load_config, request_json, ModelRequestError
    config = load_config(business / '03_AGENT/local_service_document_01/local_data_config_01/local_model_connection_01.json')
    eligible = [row for row in checks if row['bid_evidence']['material_refs']]
    calls, failures = 0, []
    for start in range(0, len(eligible), 4):
        batch = eligible[start:start + 4]
        payload = [{'id': item['check_id'], 'category': item['type'], 'requirement': item['requirement'],
                    'evidence': [{'id': ref['id'], 'kind': ref['kind'], 'subject': ref['subject'],
                                  'text': ref['excerpt'][:500]} for ref in item['bid_evidence']['material_refs'][:3]]}
                   for item in batch]
        try:
            calls += 1
            result = request_json(config, AI_PROMPT, json.dumps({'checks': payload}, ensure_ascii=False))
            answers = result.get('items')
            if not isinstance(answers, list) or len(answers) != len(batch):
                raise ValueError('AI初审数量不完整')
            by_id = {row.get('id'): row for row in answers if isinstance(row, dict)}
            if len(by_id) != len(batch):
                raise ValueError('AI初审ID不完整')
            for check in batch:
                proposal = validate_ai(check, by_id.get(check['check_id']))
                if proposal:
                    check['ai_review'] = proposal
                else:
                    failures.append({'check_id': check['check_id'], 'reason': 'AI引文或结构未通过核验'})
        except (ModelRequestError, ValueError, TypeError) as error:
            failures.extend({'check_id': item['check_id'], 'reason': str(error)[:250]} for item in batch)
    return calls, failures


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def compact(value):
    return re.sub(r'\s+', '', str(value or '')).lower()


def grams(value):
    value = re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]+', '', str(value or '')).lower()
    return {value[i:i + 2] for i in range(len(value) - 1)}


def load_cards(database, project_id):
    if not database.is_file():
        return []
    with closing(sqlite3.connect(database)) as db:
        db.execute('PRAGMA query_only=ON')
        db.row_factory = sqlite3.Row
        rows = db.execute('''SELECT c.*, s.archived_path, s.original_name,
              group_concat(b.location, '；') AS locations,
              group_concat(b.text, '\n') AS source_text
              FROM catalog_cards c JOIN catalog_sources s ON s.sha256=c.source_sha256
              LEFT JOIN catalog_card_blocks link ON link.card_id=c.id
              LEFT JOIN catalog_blocks b ON b.id=link.block_id
              WHERE s.project_id=? GROUP BY c.id''', (project_id,)).fetchall()
        raw = db.execute('''SELECT b.*, s.original_name, s.subject
              FROM catalog_blocks b JOIN catalog_sources s ON s.sha256=b.sha256
              WHERE s.project_id=? AND length(b.text)>=24''', (project_id,)).fetchall()
    cards = [{**dict(row), 'fields': json.loads(row['fields'])} for row in rows]
    cards.extend({'id': 'RAW-' + row['id'], 'category': 'raw', 'kind': 'raw',
                  'title': row['location'], 'summary': '', 'quote': row['text'][:1200],
                  'source_text': row['text'], 'fields': {}, 'subject': row['subject'],
                  'original_name': row['original_name'], 'locations': row['location'],
                  'source_sha256': row['sha256']} for row in raw)
    return cards


def score_card(requirement, card, families, anchor_score):
    if card['kind'] == 'raw' and len(compact(card['quote'])) < 65 and re.search(r'截图|复印件|附件', card['quote']):
        return 0
    body = ' '.join((card['title'], card['summary'], card['quote'],
                     ' '.join(str(value) for value in card['fields'].values())))
    if '准入' in requirement and '准入' not in body:
        return 0
    if re.search(r'人员数量|不少于\s*\d+\s*人', requirement) and not re.search(r'人员表|人员名单|研发人员|拟投入人员|团队成员', body):
        return 0
    if '学历' in requirement and not re.search(r'本科|学历|毕业证|学位', body):
        return 0
    if re.search(r'失信被执行人', requirement) and not re.search(r'失信被执行人|被执行人', body):
        return 0
    selected = families({'text': requirement})
    categories = {'registration': 'company', 'admission': 'company',
                  'finance': 'company', 'credit': 'credit',
                  'performance': 'performance', 'personnel': 'personnel'}
    if selected and card['category'] not in {categories[x] for x in selected}:
        # A card may belong to more than one shelf; let strong lexical evidence override.
        shelf = 0
    else:
        shelf = 4 if selected else 0
    qgrams = grams(requirement) - grams('投标人应当提供相关材料满足招标文件要求')
    bgrams = grams(body)
    overlap = len(qgrams & bgrams) / max(len(qgrams), 1)
    anchors = anchor_score({'text': requirement}, body)
    score = overlap * 12 + min(anchors, 6) + shelf
    if card['kind'] == 'evidence':
        score += 2
    if card['kind'] == 'template':
        score -= 5
    if card['kind'] == 'raw':
        score -= 2
    if len(compact(card['quote'])) < 12:
        score -= 2
    if overlap < .08 and anchors < 1.6:
        return 0
    return round(score, 3)


def run(report_path, database, project_id, business, use_ai=False):
    sys.path.insert(0, str(business / '01_LOCAL/local_service_compliance_01'))
    from local_tool_direct_evidence_01 import route, families, anchor_score
    report = read(report_path)
    cards = load_cards(database, project_id)
    checks, excluded = [], Counter()
    for number, req in enumerate(report.get('candidates', []), 1):
        text = str(req.get('text') or '').strip()
        domain = domain_of(text)
        if not text or req.get('category') not in ('qualification', 'scoring', 'rejection') or not domain:
            excluded['not_target_condition'] += 1
            continue
        category = req['category']
        route_name = route({'text': text})
        if route_name != 'document_review':
            excluded[route_name] += 1
            continue
        ranked = sorted(
            ((score_card(text, card, families, anchor_score), card) for card in cards),
            key=lambda item: item[0], reverse=True)
        ranked = [(score, card) for score, card in ranked if score >= 4.0][:5]
        refs = [{'id': card['id'], 'source': card['original_name'],
                 'location': card['locations'] or '', 'excerpt': card['quote'][:500],
                 'subject': card['subject'], 'category': card['category'],
                 'kind': card['kind'], 'score': score,
                 'source_sha256': card['source_sha256'],
                 'evidence_level': 'unverified_source_candidate'}
                for score, card in ranked]
        status = 'awaiting_human_review' if refs else 'insufficient_evidence'
        reason = ('找到材料候选；尚需核对具体门槛、主体和证明效力' if refs
                  else '未找到可比较材料；不能据此判定不满足')
        sources = req.get('sources') or []
        checks.append({'check_id': 'CHK-' + hashlib.sha256((str(number) + text).encode()).hexdigest()[:12],
                       'requirement_id': f'C{number}', 'type': category, 'domain': domain,
                       'label': {'qualification': '资格门槛', 'scoring': '评分机会',
                                 'rejection': '否决风险'}[category],
                       'requirement': text,
                       'tender_source': {'pages': [x.get('page') for x in sources if x.get('page')],
                                         'quotes': [x.get('quote') for x in sources if x.get('quote')]},
                       'bid_evidence': {'material_refs': refs}, 'status': status,
                       'reason': reason, 'next_action': '逐项核对门槛、材料值及证明效力',
                       'route': route_name, 'review': 'unreviewed'})
    calls, failures = ai_review(checks, business) if use_ai else (0, [])
    return {'schema_version': 3, 'stage': '3.2.3',
            'scope': '招标条件对照企业材料；AI只作初审；最终结论由人工确认',
            'inputs': {'tender_report': str(report_path), 'catalog_database': str(database),
                       'project_id': project_id,
                       'material_cards': sum(card['kind'] != 'raw' for card in cards),
                       'raw_blocks': sum(card['kind'] == 'raw' for card in cards),
                       'response_matrix': None, 'ai_called': bool(calls), 'ai_calls': calls},
            'coverage': {'checks': len(checks), 'excluded': dict(excluded),
                         'by_domain': dict(Counter(x['domain'] for x in checks)),
                         'ai_failures': failures,
                         'with_material_candidates': sum(bool(x['bid_evidence']['material_refs']) for x in checks),
                         'without_material_candidates': sum(not x['bid_evidence']['material_refs'] for x in checks),
                         'by_status': dict(Counter(x['status'] for x in checks))},
            'final_decision': 'requires_human_review', 'checks': checks}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--report', required=True, type=Path)
    parser.add_argument('--database', required=True, type=Path)
    parser.add_argument('--project-id', required=True)
    parser.add_argument('--business', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--ai', action='store_true')
    args = parser.parse_args()
    result = run(args.report, args.database, args.project_id, args.business, args.ai)
    args.output.mkdir(parents=True, exist_ok=True)
    target = args.output / '3.2.3-符合性检查.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'checks': result['coverage']['checks'],
                      'with_material_candidates': result['coverage']['with_material_candidates'],
                      'without_material_candidates': result['coverage']['without_material_candidates']},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
