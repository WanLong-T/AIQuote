"""A tender-scoped fact snapshot with source quotations and review states."""
from __future__ import annotations

import json
from pathlib import Path


def build_fact_snapshot(report_path: Path, report: dict, tender_identity: dict) -> dict:
    facts = []
    analysis_file = report.get('full_analysis_file')
    if analysis_file:
        path = report_path.parent / Path(analysis_file).name
        if path.is_file():
            analysis = json.loads(path.read_text(encoding='utf-8'))
            if analysis.get('source_sha256') != report.get('source_sha256'):
                raise ValueError('18项分析档案与招标文件校验值不一致')
            for task in analysis.get('tasks', []):
                for item in task.get('items', []):
                    facts.append({'task_id': task['id'], 'value': item['value'],
                                  'quote': item['quote'], 'page': item['page'],
                                  'status': 'candidate', 'source_segment_id': item['segment_id']})
    return {'schema_version': 1, 'stage': '3.2.2_global_facts',
            'tender_sha256': report['source_sha256'],
            'project_name_candidate': tender_identity.get('project_name', ''),
            'project_code_candidate': tender_identity.get('project_code', ''),
            'facts': facts, 'confirmation_status': 'pending_human_review',
            'note': '历史投标材料不进入本次招标事实；冲突值由人工核对原文后确认'}
