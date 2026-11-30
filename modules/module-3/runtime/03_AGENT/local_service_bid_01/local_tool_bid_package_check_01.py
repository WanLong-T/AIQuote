"""Module 3 draft-package checks with traceable, non-final findings."""
from __future__ import annotations

import re


def check_package(requirements: list[dict], files: list[dict]) -> dict:
    issues = []
    seen_passages = {}
    for row in requirements:
        identity = row['requirement_id']
        pages = row.get('source_pages') or []
        if not pages:
            issues.append({'requirement_id': identity, 'kind': 'source_location_missing',
                           'status': 'manual_review_required', 'detail': '条款缺少来源页码'})
        role = row['role']
        matches = row.get('material_matches') or []
        if role in ('qualification', 'proof_scoring'):
            if not matches:
                issues.append({'requirement_id': identity, 'kind': 'material_candidate_missing',
                               'status': 'missing_material', 'detail': '未检索到对应材料候选'})
            elif all(hit.get('evidence_level') != 'unverified_source_file' for hit in matches):
                issues.append({'requirement_id': identity, 'kind': 'proof_source_unverified',
                               'status': 'manual_review_required',
                               'detail': '仅找到历史文字或 OCR 候选，尚无可核对的独立证明文件'})
        if role == 'technical_action':
            draft = row.get('draft', '').strip()
            if (not draft or draft.startswith('【')) and not row.get('technical_section_ids'):
                issues.append({'requirement_id': identity, 'kind': 'technical_draft_missing',
                               'status': 'needs_writing', 'detail': '技术正文未形成可复核草稿'})
            else:
                for paragraph in re.split(r'\n\s*\n|\n(?=##?\s)', draft):
                    compact = re.sub(r'\s+', '', paragraph)
                    if len(compact) < 80:
                        continue
                    key = compact[:200]
                    previous = seen_passages.get(key)
                    if previous and previous != identity:
                        issues.append({'requirement_id': identity, 'related_requirement_id': previous,
                                       'kind': 'repeated_technical_text', 'status': 'manual_review_required',
                                       'detail': '两个技术章节出现相同长段落'})
                    seen_passages[key] = identity
    expected = {'商务标', '技术标', '资格审查文件', '报价函', '偏离表'}
    if not any(row.get('role') == 'technical_action' for row in requirements):
        expected.discard('技术标')
    actual = {row['file'].removesuffix('_工作稿.docx') for row in files}
    for category in sorted(expected - actual):
        issues.append({'requirement_id': None, 'kind': 'volume_missing',
                       'status': 'blocked', 'detail': f'{category}未生成'})
    return {'schema_version': 1, 'stage': '3.3-pre_review',
            'result': 'manual_review_required', 'issue_count': len(issues), 'issues': issues,
            'scope': '来源、材料级别、技术正文和重复段落的确定性检查；不作资格通过或模拟得分结论'}
