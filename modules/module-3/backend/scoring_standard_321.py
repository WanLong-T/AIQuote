"""Turn 3.2.1 scoring candidates and their PDF table into a cited scoring rubric.

This is a table-structure pass, not a second AI extraction. Unmatched rows and
incomplete source coverage remain visible for review.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


def compact(value: str) -> str:
    return re.sub(r'\s+', '', value or '')


def number(value: str) -> float | None:
    value = compact(value)
    if re.fullmatch(r'\d+(?:\.\d+)?', value):
        return float(value)
    return None


def bands(value: str) -> list[dict]:
    parts = re.split(r'(?=\d+[、.．]\s*)', value)
    result = []
    for part in parts:
        match = re.search(r'得\s*(\d+(?:\.\d+)?)\s*[-—–~至]\s*(\d+(?:\.\d+)?)\s*分|得\s*(\d+(?:\.\d+)?)\s*分', part)
        if match:
            low = float(match.group(1) or match.group(3))
            high = float(match.group(2) or match.group(3))
            result.append({'min': low, 'max': high, 'description': part.strip()})
    return result


def group_name(value: str) -> str:
    value = re.sub(r'^\s*\d+(?:\.\d+)*[（(]\d+[）)]\s*', '', value)
    value = re.sub(r'[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]', '', value)
    return compact(value)


def scoring_domain(group: str) -> str:
    if re.search(r'技术|施工组织|实施方案|服务方案', group):
        return 'technical'
    if re.search(r'报价|价格|经济标', group):
        return 'price'
    if re.search(r'商务|资信|业绩|人员', group):
        return 'business'
    return 'unclassified'


def candidate_key(row: dict) -> str:
    payload = json.dumps([row.get('category'), row.get('text'), row.get('sources')],
                         ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:20]


def build(report: dict, pdf: Path, decisions: dict | None = None) -> dict:
    import pdfplumber

    if hashlib.sha256(pdf.read_bytes()).hexdigest() != report.get('source_sha256'):
        raise ValueError('评分标准来源PDF与3.2.1报告哈希不一致')

    decisions = decisions or {}
    candidates = []
    for row in report.get('candidates', []):
        key = candidate_key(row)
        choice = decisions.get(key, {})
        if choice.get('decision') == 'rejected':
            continue
        if (choice.get('category') or row.get('category')) == 'scoring':
            candidates.append((key, row, choice))
    page_set = {source['page'] for _, row, _ in candidates for source in row.get('sources', [])}
    criteria: list[dict] = []
    groups: dict[str, dict] = {}
    current_group = ''
    with pdfplumber.open(pdf) as document:
        for page_no in sorted(page_set):
            for table in document.pages[page_no - 1].extract_tables():
                if not table:
                    continue
                headers = [compact(str(cell or '')) for cell in table[0]]
                score_col = next((i for i, cell in enumerate(headers) if cell in ('分值', '分数', '得分', '满分')),
                                 None)
                rule_col = next((i for i, cell in enumerate(headers) if '评审标准' in cell or '评分标准' in cell),
                                None)
                if score_col is None or rule_col is None or rule_col <= score_col:
                    continue
                for row_no, row in enumerate(table[1:], 2):
                    cells = [str(cell or '').strip() for cell in row]
                    if len(cells) <= rule_col:
                        continue
                    score = number(cells[score_col])
                    title = compact(cells[score_col - 1])
                    rule = cells[rule_col].strip()
                    group_cell = cells[0].strip()
                    if score is None:
                        if not title and not group_cell and rule and criteria:
                            criteria[-1]['rule_text'] += '\n' + rule
                            if page_no not in criteria[-1]['source_pages']:
                                criteria[-1]['source_pages'].append(page_no)
                        continue
                    if score <= 0 or not rule or not title:
                        continue
                    if group_cell and score_col > 1:
                        current_group = group_name(group_cell)
                        cap = re.search(r'[（(]\s*(\d+(?:\.\d+)?)\s*分\s*[）)]', group_cell)
                        groups[current_group] = {'name': current_group,
                                                 'max_score': float(cap.group(1)) if cap else None,
                                                 'source_pages': [page_no]}
                    if score_col == 1:
                        current_group = group_name(title)
                        groups[current_group] = {'name': current_group, 'max_score': score,
                                                 'source_pages': [page_no]}
                    if not current_group:
                        current_group = '未分组'
                        groups.setdefault(current_group, {'name': current_group, 'max_score': None,
                                                          'source_pages': [page_no]})
                    item_id = 'SCORE-' + hashlib.sha256(f'{page_no}|{row_no}|{current_group}|{title}'.encode()).hexdigest()[:16]
                    criteria.append({'id': item_id, 'group': current_group,
                                     'domain': scoring_domain(current_group),
                                     'title': current_group if score_col == 1 else title,
                                     'max_score': score, 'rule_text': rule,
                                     'source_pages': [page_no], 'source_table_row': row_no,
                                     'source': '3.2.1招标PDF评分表'})
    for item in criteria:
        item['bands'] = bands(item['rule_text'])
        item['method'] = ('graded' if any(band['min'] != band['max'] for band in item['bands']) else
                          'formula' if '价格得分' in item['rule_text'] or '评标价' in item['rule_text'] else
                          'rule_based')
        source = compact(item['title'] + item['rule_text'])
        linked = []
        for key, row, choice in candidates:
            if not any(s.get('page') in item['source_pages'] for s in row.get('sources', [])):
                continue
            quote = compact(''.join(s.get('quote', '') for s in row.get('sources', [])))
            if quote and len(quote) >= 8 and quote in source:
                linked.append({'key': key, 'decision': choice.get('decision', 'pending')})
        item['candidate_links'] = linked
        item['review_flags'] = []
        if not linked:
            item['review_flags'].append('3.2.1评分候选未覆盖此表格行')
        if item['domain'] == 'unclassified':
            item['review_flags'].append('评分分组待确认')
        if item['method'] == 'graded' and max((band['max'] for band in item['bands']), default=0) > item['max_score']:
            item['review_flags'].append('分档上限超过评分项满分')
        if item['method'] == 'graded' and not any(band['min'] == 0 for band in item['bands']):
            item['review_flags'].append('未读到零分档')
    for group in groups.values():
        group['items'] = [item['id'] for item in criteria if item['group'] == group['name']]
        group['item_score_sum'] = sum(item['max_score'] for item in criteria if item['group'] == group['name'])
        group['review_flags'] = []
        if group['max_score'] is not None and group['item_score_sum'] != group['max_score']:
            group['review_flags'].append('子项分值之和与组满分不一致')
    return {'stage': '3.2.1-scoring-standard', 'schema_version': 1,
            'source_sha256': report.get('source_sha256'),
            'coverage': report.get('coverage', {}),
            'groups': list(groups.values()), 'criteria': criteria,
            'total_score': sum(group['max_score'] or 0 for group in groups.values()),
            'status': 'needs_review' if not criteria or any(item['review_flags'] for item in criteria) or
                      any(group['review_flags'] for group in groups.values()) or
                      report.get('coverage', {}).get('chunks_failed') else 'structured',
            'scope': '仅整理3.2.1评分候选对应的原PDF评分表；缺失候选与分值不一致保留待核'}


def save(report_path: Path, pdf: Path, output: Path, decisions_path: Path | None = None) -> dict:
    report = json.loads(report_path.read_text(encoding='utf-8-sig'))
    decisions = json.loads(decisions_path.read_text(encoding='utf-8')) if decisions_path and decisions_path.is_file() else {}
    result = build(report, pdf, decisions)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    matrix = [{'no': index, 'role': 'technical_action', 'requirement_id': item['id'],
               'text': f"评分项分值 {item['max_score']:g} 分。{item['title']}。{item['rule_text']}",
               'source_pages': item['source_pages'], 'source_quote': item['rule_text'][:300]}
              for index, item in enumerate(result['criteria'], 1) if item['domain'] == 'technical']
    (output.parent / '3.2.1-技术评分矩阵.json').write_text(
        json.dumps(matrix, ensure_ascii=False, indent=2), encoding='utf-8')
    return result
