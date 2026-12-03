"""3.2.3: source-linked, conservative bid compliance precheck.

Inputs are the 3.2.1 candidate report and, when available, the 3.2.2
response matrix/manifest. This is a precheck, not an award or eligibility ruling.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from local_tool_bid_verified_evidence_323 import (evaluate as evaluate_verified_evidence,
                                                   ocr_candidates)


ROLES = {'qualification', 'proof_scoring', 'rejection', 'technical_action',
         'price_rule', 'evidence_rule'}
LABELS = {'qualification': '资格条件', 'proof_scoring': '评分证明',
          'rejection': '否决条款', 'technical_action': '技术响应',
          'price_rule': '报价规则', 'evidence_rule': '证明规则'}


def _read(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def _text(value):
    return str(value or '').strip()


def _candidate_rows(report):
    rows = report.get('candidates') or []
    out = []
    for index, item in enumerate(rows, 1):
        category = item.get('category')
        role = {'scoring': 'proof_scoring'}.get(category, category)
        if role not in ROLES:
            continue
        sources = item.get('sources') or []
        out.append({'requirement_id': f'C{index}', 'role': role,
                    'text': _text(item.get('text')),
                    'source_pages': [s.get('page') for s in sources if s.get('page') is not None],
                    'source_quotes': [_text(s.get('quote')) for s in sources if s.get('quote')],
                    'material_matches': []})
    return out


def _source(row):
    return {'pages': row.get('source_pages') or [],
            'quotes': row.get('source_quotes') or [],
            'requirement_id': row.get('requirement_id') or f"R{row.get('no', '?')}"}


def _kind(text):
    if re.search(r'工期|服务期|交付期|完成期限', text):
        return 'duration'
    if re.search(r'项目负责人|技术负责人|团队|人员|社保|工程师|职称', text):
        return 'personnel'
    if re.search(r'业绩|项目经验|合同|验收', text):
        return 'experience'
    if re.search(r'资质|许可证|证书|营业执照|信用代码', text):
        return 'qualification'
    return 'general'


def _duration(text):
    m = re.search(r'(?:不超过|不高于|≤|最多|以内|限期|为|计划|拟定|承诺)\s*(\d+(?:\.\d+)?)\s*(工作日|日历天|天|个月|月)', text)
    if not m:
        return None
    value = float(m.group(1))
    unit = m.group(2)
    return (value, {'日历天': '天', '工作日': '工作日', '个月': '月', '月': '月', '天': '天'}[unit])


def _match_refs(row):
    refs = []
    for hit in row.get('material_matches') or []:
        if not isinstance(hit, dict):
            continue
        refs.append({'id': hit.get('id'), 'source': hit.get('source'),
                     'location': hit.get('location'), 'evidence_level': hit.get('evidence_level'),
                     'excerpt': _text(hit.get('text'))[:240]})
    return refs


def _effective_role(row):
    role = row.get('role')
    text = _text(row.get('text'))
    if role == 'score_header' and re.search(r'业绩|项目经验', text) and re.search(r'每提供|提供\s*\d+\s*个|近\s*\d+\s*年', text):
        return 'proof_scoring'
    return role


def _bid_excerpt(requirement, bid_text):
    if not bid_text:
        return ''
    tokens = [x for x in re.split(r'[^\u4e00-\u9fffA-Za-z0-9]+', requirement)
              if len(x) >= 4]
    for token in tokens[:12]:
        pos = bid_text.find(token)
        if pos >= 0:
            return bid_text[max(0, pos - 90):pos + 240]
    return ''


def _submission_documents(directory):
    from docx import Document
    passages = []
    files = sorted(directory.glob('*.docx'))
    for path in files:
        doc = Document(path)
        passages.append(f'【文件：{path.name}】')
        passages.extend(p.text for p in doc.paragraphs if p.text.strip())
        for table in doc.tables:
            for row in table.rows:
                passages.append(' | '.join(cell.text for cell in row.cells))
    return '\n'.join(passages), [p.name for p in files]


def inspect(row, bid_text):
    role, text = _effective_role(row), row['text']
    kind = _kind(text)
    refs = _match_refs(row)
    response = _text(row.get('draft'))
    bid_excerpt = _bid_excerpt(text, bid_text)
    section_ids = row.get('technical_section_ids') or []
    status, severity, reason, action = ('manual_review_required', 'P1',
        '尚无足够的本次投标证据作确定性判断', '核对本次投标文件及独立证明原件')
    if role in ('qualification', 'proof_scoring', 'evidence_rule'):
        if not refs:
            status, reason = 'missing_material', '未关联到材料候选；不能据此断定原件不存在'
            action = '补充并关联本次有效证明材料'
        elif not any(hit.get('evidence_level') == 'verified_source_file' for hit in refs):
            status = 'missing_verified_proof'
            reason = '当前关联的是历史文本或 OCR 等候选，未见已核对的独立证明原件'
            action = '补充证书、合同及验收、人员社保等对应原件并核对主体和日期'
        else:
            reason = '找到材料候选，但尚未核对主体、适用范围、有效期及原件'
        if role == 'proof_scoring':
            severity = 'P1'
        elif role == 'evidence_rule':
            severity = 'P1'
    elif role == 'rejection':
        reason = '招标文件列有否决条件；尚未核实本次投标是否触发'
        action = '按招标原文核对本次文件与签章等可核验事实'
        if re.search(r'项目废标|采购项目废标', text):
            severity = 'P1'
            reason = '此处可能是采购项目废标，不应直接认定为投标人被否决'
    elif role == 'technical_action':
        severity = 'P1'
        if not section_ids and (not response or response.startswith('【')):
            status, reason = 'missing_response', '没有关联已生成技术章节或有效正文'
            action = '补齐技术响应并关联对应章节'
        else:
            reason = '已有技术响应线索，仍需按评分细则核对内容与证明'
            action = '人工对照评分细则与技术章节'
    elif role == 'price_rule':
        severity = 'P1'
        reason = '报价规则需与本次确认的报价文件逐项对照'
        action = '核对金额、单位、公式及招标限定'

    numeric = None
    if kind == 'duration':
        required = _duration(text)
        offered = _duration(response) if response and not response.startswith('【') else None
        if required and offered:
            numeric = {'required': required, 'offered': offered}
            if required[1] == offered[1] and offered[0] > required[0]:
                status = 'conflict'
                severity = 'P0' if role == 'rejection' or re.search(r'无效|否决', text) else 'P1'
                reason = '本次响应工期超过招标上限；需核对原文语义与实际承诺'
                action = '核对并修正本次工期承诺'
            elif required[1] != offered[1]:
                reason = '招标与响应工期单位不同，不能直接比较'
    requirement_id = row.get('requirement_id') or f"R{row.get('no', '?')}"
    return {'check_id': 'CHK-' + hashlib.sha256((str(requirement_id) + text).encode()).hexdigest()[:12],
            'requirement_id': requirement_id, 'type': role, 'label': LABELS[role],
            'subject': kind, 'requirement': text, 'tender_source': _source(row),
            'bid_evidence': {'draft_excerpt': response[:300], 'submission_excerpt': bid_excerpt,
                             'technical_section_ids': section_ids,
                             'material_refs': refs, 'submission_text_loaded': bool(bid_text)},
            'numeric_check': numeric, 'status': status, 'priority': severity,
            'potential_impact': '投标无效/否决' if role == 'rejection' else '失分或待补证明',
            'reason': reason, 'next_action': action, 'review': 'unreviewed'}


def run(report_path, matrix_path=None, submission_text=None, submission_dir=None,
        ruleset_path=None, evidence_register_path=None):
    report = _read(report_path)
    matrix = _read(matrix_path) if matrix_path else None
    rows = matrix if isinstance(matrix, list) else _candidate_rows(report)
    if isinstance(matrix, list):
        source_by_text = {re.sub(r'\s+', '', x['text']): x for x in _candidate_rows(report)}
        rows = [dict(row, source_quotes=source_by_text.get(
                    re.sub(r'\s+', '', _text(row.get('text'))), {}).get('source_quotes', []))
                for row in rows]
    bid_text = submission_text.read_text(encoding='utf-8-sig') if submission_text else ''
    docx_text, docx_files = _submission_documents(submission_dir) if submission_dir else ('', [])
    bid_text = '\n'.join((bid_text, docx_text)).strip()
    checks = [inspect(row, bid_text) for row in rows if _effective_role(row) in ROLES and _text(row.get('text'))]
    verified = None
    if ruleset_path or evidence_register_path:
        if not (ruleset_path and evidence_register_path):
            raise ValueError('结构化规则与证据登记文件必须同时提供')
        ruleset, register = _read(ruleset_path), _read(evidence_register_path)
        if not isinstance(ruleset, dict) or not isinstance(register, dict):
            raise ValueError('结构化规则与证据登记必须是 JSON 对象')
        if str(ruleset.get('tender_sha256', '')).lower() != str(report.get('source_sha256', '')).lower():
            raise ValueError('结构化规则的招标文件 SHA-256 与 3.2.1 报告不一致')
        known_ids = {str(row.get('requirement_id') or f"R{row.get('no', '?')}") for row in rows}
        rule_ids = {str(row.get('requirement_id')) for row in ruleset.get('requirements') or []}
        if rule_ids - known_ids:
            raise ValueError('结构化规则引用了当前招标报告中不存在的要求编号')
        verified = evaluate_verified_evidence(ruleset, register)
        required_ids = {str(row.get('requirement_id') or f"R{row.get('no', '?')}")
                        for row in rows if row.get('role') in ('qualification', 'rejection')}
        uncovered = sorted(required_ids - rule_ids)
        verified['uncovered_qualification_or_rejection_ids'] = uncovered
        if uncovered and verified['qualification_precheck'] == 'supported_by_verified_records':
            verified['qualification_precheck'] = 'manual_review_required'
    return {'schema_version': 1, 'stage': '3.2.3', 'scope': '模拟符合性预检查，非正式资格或评标结论',
            'inputs': {'tender_report': str(report_path), 'response_matrix': str(matrix_path) if matrix_path else None,
                       'submission_text': str(submission_text) if submission_text else None,
                       'submission_dir': str(submission_dir) if submission_dir else None,
                       'submission_docx_files': docx_files},
            'coverage': {'checks': len(checks), 'by_status': dict(Counter(x['status'] for x in checks)),
                         'by_type': dict(Counter(x['type'] for x in checks))},
            'final_decision': 'manual_review_required' if checks else 'blocked_no_rules',
            'verified_evidence': verified, 'checks': checks}


def main():
    p = argparse.ArgumentParser(description='3.2.3 招标条款与本次投标材料逐项模拟符合性检查')
    p.add_argument('--report', type=Path, required=True, help='3.2.1 候选与覆盖报告 JSON')
    p.add_argument('--matrix', type=Path, help='3.2.2 招标要求响应矩阵 JSON')
    p.add_argument('--submission-text', type=Path, help='本次投标文件的 UTF-8 纯文本，可选')
    p.add_argument('--submission-dir', type=Path, help='本次投标工作稿 DOCX 所在目录，可选')
    p.add_argument('--ruleset', type=Path, help='人工确认的本项目结构化检查规则 JSON')
    p.add_argument('--evidence-register', type=Path, help='来源文件和字段已核对的材料登记 JSON')
    p.add_argument('--ocr-database', type=Path, help='本地 RapidOCR 图片材料索引，仅生成待核候选')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    result = run(args.report, args.matrix, args.submission_text, args.submission_dir,
                 args.ruleset, args.evidence_register)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / '3.2.3-符合性检查.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    if args.ocr_database:
        leads = ocr_candidates(args.ocr_database)
        (args.output / '3.2.3-OCR材料候选.json').write_text(
            json.dumps({'status': 'candidate_only', 'records': leads}, ensure_ascii=False, indent=2), encoding='utf-8')
    with (args.output / '3.2.3-人工校核清单.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['检查ID', '要求ID', '类型', '招标页码', '招标要求', '状态', '优先级', '原因', '材料候选', '下一步'])
        for item in result['checks']:
            writer.writerow([item['check_id'], item['requirement_id'], item['label'],
                             '、'.join(map(str, item['tender_source']['pages'])), item['requirement'],
                             item['status'], item['priority'], item['reason'],
                             '；'.join(str(r['source']) for r in item['bid_evidence']['material_refs']), item['next_action']])
    print(json.dumps({'output': str(args.output), **result['coverage'],
                      'final_decision': result['final_decision']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
