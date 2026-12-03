"""Local module-three HTTP adapter for the existing Python command line tools."""
from __future__ import annotations

import json
import hashlib
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timezone
from collections import Counter
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from draft_workspace import build_workspace, read_workspace, render_workspace, save_workspace, update_workspace
from scoring_standard_321 import save as save_scoring_standard

ROOT = Path(__file__).resolve().parents[3]
BUSINESS = Path(os.environ.get('AIQUOTE_BUSINESS_ROOT', str(ROOT / 'modules/module-3/runtime')))
PYTHON = Path(os.environ.get('AIQUOTE_PYTHON', sys.executable))
DATA = Path(os.environ.get('AIQUOTE_MODULE3_DATA_ROOT', str(ROOT / 'local_module3_runs')))
DATA.mkdir(exist_ok=True)
CATALOG_DIR = ROOT / 'local_module3_catalog'
CATALOG_DB = CATALOG_DIR / 'enterprise_materials.sqlite3'
CATALOG_ARCHIVE = CATALOG_DIR / 'sources'
JOBS: dict[str, dict] = {}
LOCK = threading.Lock()
MAX_UPLOAD = 145 * 1024 * 1024  # JSON base64 envelope for one 100 MB source file.


def read_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else None


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ''


def check_signature(project: Path) -> str:
    meta = read_json(project / 'project.json') or {}
    material_hashes = []
    for row in meta.get('material_files', []):
        material_hashes.append(file_hash(project / 'materials' / row['stored']))
    card_rows = []
    if CATALOG_DB.is_file():
        with closing(sqlite3.connect(CATALOG_DB)) as db:
            card_rows = db.execute('''SELECT c.id,c.category,c.kind,c.summary,c.fields,c.quote
                  FROM catalog_cards c JOIN catalog_sources s ON s.sha256=c.source_sha256
                  WHERE s.project_id=? ORDER BY c.id''', (meta.get('id'),)).fetchall()
    payload = [file_hash(file_for(project, 'extract')),
               file_hash(project / 'requirement_decisions.json'),
               file_hash(file_for(project, 'material')), material_hashes, card_rows]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def materials_ready(project: Path, meta: dict) -> bool:
    report = read_json(file_for(project, 'material')) or {}
    processed = {row.get('stored'): row.get('sha256') for row in report.get('files', [])}
    return bool(meta.get('material_files')) and all(
        (project / 'materials' / row['stored']).is_file()
        and processed.get(row['stored']) == file_hash(project / 'materials' / row['stored'])
        for row in meta['material_files'])


def check_current(project: Path) -> bool:
    snapshot = read_json(project / 'check_snapshot.json') or {}
    meta = read_json(project / 'project.json') or {}
    return bool(file_for(project, 'check').is_file()
                and materials_ready(project, meta)
                and snapshot.get('signature') == check_signature(project))


def check_confirmed(project: Path) -> bool:
    confirmation = read_json(project / 'check_confirmation.json') or {}
    return bool(check_current(project)
                and confirmation.get('signature') == check_signature(project)
                and confirmation.get('check_sha256') == file_hash(file_for(project, 'check'))
                and confirmation.get('issue_sha256') == file_hash(project / 'issue_actions.json'))


def remove_uploaded(project: Path, folder: str, stored: str):
    if not re.fullmatch(r'[a-f0-9]{32}\.(?:pdf|docx|txt)', stored or ''):
        raise ValueError('上传文件编号无效')
    target = project / folder / stored
    if target.is_file():
        target.unlink()


def remove_material(project: Path, meta: dict, stored: str):
    entry = next((row for row in meta.get('material_files', []) if row.get('stored') == stored), None)
    if not entry:
        raise ValueError('企业材料不存在')
    source = project / 'materials' / stored
    digest = file_hash(source)
    if digest and CATALOG_DB.is_file():
        with closing(sqlite3.connect(CATALOG_DB)) as db, db:
            owner = db.execute('SELECT project_id FROM catalog_sources WHERE sha256=?',
                               (digest,)).fetchone()
            if owner and owner[0] == meta['id']:
                ids = [row[0] for row in db.execute(
                    'SELECT id FROM catalog_cards WHERE source_sha256=?', (digest,))]
                for identity in ids:
                    db.execute('DELETE FROM catalog_card_blocks WHERE card_id=?', (identity,))
                    db.execute('DELETE FROM logical_components WHERE id=?', (identity,))
                db.execute('DELETE FROM catalog_cards WHERE source_sha256=?', (digest,))
                db.execute('DELETE FROM catalog_blocks WHERE sha256=?', (digest,))
                db.execute('DELETE FROM catalog_sources WHERE sha256=?', (digest,))
    remove_uploaded(project, 'materials', stored)
    meta['material_files'] = [row for row in meta['material_files'] if row['stored'] != stored]
    (project / 'project.json').write_text(json.dumps(meta, ensure_ascii=False), encoding='utf-8')
    old = read_json(file_for(project, 'material'))
    if old:
        old['files'] = [row for row in old.get('files', []) if row.get('stored') != stored]
        old['file_count'] = len(old['files'])
        old['new_components'] = sum(row.get('new_components', 0) for row in old['files'])
        if old['files']:
            file_for(project, 'material').write_text(json.dumps(old, ensure_ascii=False, indent=2), encoding='utf-8')
        else:
            file_for(project, 'material').unlink()
    return {'removed': stored, 'project': meta}


def reset_unparsed_uploads(project: Path, meta: dict):
    downstream = any(file_for(project, stage).is_file()
                     for stage in ('draft', 'check', 'variants', 'review'))
    tender_resettable = (bool(meta.get('tender_file')) and not downstream
                         and not (project / 'extract').exists())
    removed_tender = 0
    if tender_resettable:
        remove_uploaded(project, 'tender', meta['tender_file'])
        meta['tender_file'] = None
        meta['tender_name'] = None
        removed_tender = 1
    ingested = {row.get('stored') for row in
                (read_json(file_for(project, 'material')) or {}).get('files', [])}
    pending = ([] if downstream else [row for row in meta.get('material_files', [])
                                       if row.get('stored') not in ingested])
    for row in pending:
        remove_uploaded(project, 'materials', row['stored'])
    removed_ids = {row.get('stored') for row in pending}
    meta['material_files'] = [row for row in meta.get('material_files', [])
                              if row.get('stored') not in removed_ids]
    (project / 'project.json').write_text(json.dumps(meta, ensure_ascii=False), encoding='utf-8')
    return {'project': meta, 'removed_tender': removed_tender,
            'removed_materials': len(pending),
            'tender_retained': bool(meta.get('tender_file'))}


def file_for(project: Path, stage: str):
    mapping = {
        'material': project / 'material_ingest/材料提取与入库.json',
        'extract': project / 'extract/3.2.1-候选与覆盖报告.json',
        'draft': project / 'draft/3.2.2-生成清单.json',
        'check': project / 'check/3.2.3-符合性检查.json',
        'variants': project / 'variants/3.2.4-三版本总览.json',
        'review': project / 'review/3.3-技术标模拟评审.json',
    }
    return mapping[stage]


def refresh_scoring_standard(project: Path):
    meta = read_json(project / 'project.json') or {}
    report = file_for(project, 'extract')
    if not report.is_file() or not meta.get('tender_file'):
        return None
    return save_scoring_standard(report, project / 'tender' / meta['tender_file'],
                                 project / 'extract/3.2.1-评分标准.json',
                                 project / 'requirement_decisions.json')


def candidate_key(row: dict) -> str:
    value = json.dumps([row.get('category'), row.get('text'), row.get('sources')],
                       ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(value.encode('utf-8')).hexdigest()[:20]


def reviewed_report(project: Path) -> Path:
    original = file_for(project, 'extract')
    report = read_json(original)
    if not report:
        return original
    decisions = read_json(project / 'requirement_decisions.json') or {}
    if not decisions:
        return original
    rows = []
    for row in report.get('candidates', []):
        choice = decisions.get(candidate_key(row), {})
        if choice.get('decision') == 'rejected':
            continue
        item = dict(row)
        if choice.get('decision') == 'edited':
            item['category'] = choice['category']
            item['text'] = choice['text']
        rows.append(item)
    report['candidates'] = rows
    report['reviewed_candidate_count'] = len(rows)
    target = project / 'extract/3.2.1-网页处理后要求.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return target


def summary(project: Path):
    meta = read_json(project / 'project.json') or {}
    extraction = read_json(file_for(project, 'extract'))
    scoring_standard = read_json(project / 'extract/3.2.1-评分标准.json')
    material_ingest = read_json(file_for(project, 'material'))
    draft = read_json(file_for(project, 'draft'))
    check = read_json(file_for(project, 'check'))
    issue_actions = read_json(project / 'issue_actions.json') or {}
    if check:
        check = {**check, 'checks': [{**row, 'web_issue': issue_actions.get(row.get('check_id'), {})}
                                      for row in check.get('checks', [])]}
    variants = read_json(file_for(project, 'variants'))
    review = read_json(file_for(project, 'review'))
    score_overrides = read_json(project / 'review_overrides.json') or {'scores': {}}
    if review:
        review = {**review, 'findings': [{**row, 'web_override': score_overrides.get('scores', {}).get(row.get('id'))}
                                         for row in review.get('findings', [])]}
    draft_workspace = read_workspace(project / 'draft')
    draft_resume_available = (project / 'draft').is_dir() and draft is None
    final_draft_ready = (project / 'draft/初稿/3.2.2-生成清单.json').is_file()
    matrix = read_json(project / 'draft/3.2.2-招标要求响应矩阵.json')
    decisions = read_json(project / 'requirement_decisions.json') or {}
    checkpoint = read_json(project / 'extract/3.2.1-断点记录.json') or {}
    material_checkpoints = [read_json(path) or {} for path in
                            (project / 'material_ingest').glob('checkpoint-*.json')]
    candidates = extraction.get('candidates', []) if extraction else []
    candidates = [{**row, 'key': candidate_key(row),
                   'web_decision': decisions.get(candidate_key(row), {})} for row in candidates]
    if extraction:
        extraction = {**extraction, 'candidates': candidates}
    checks = check.get('checks', []) if check else []
    files = []
    for folder in ('material_ingest', 'extract', 'draft', 'check', 'variants', 'review'):
        base = project / folder
        if base.is_dir():
            for item in base.rglob('*'):
                if item.is_file() and item.suffix.lower() in ('.docx', '.json', '.csv'):
                    files.append({'name': item.name, 'path': item.relative_to(project).as_posix(), 'size': item.stat().st_size})
    return {
        'project': meta, 'extraction': extraction, 'scoring_standard': scoring_standard,
        'material_ingest': material_ingest,
        'draft': draft, 'draft_workspace': draft_workspace, 'draft_resume_available': draft_resume_available,
        'final_draft_ready': final_draft_ready,
        'matrix': matrix, 'check': check, 'variants': variants, 'review': review, 'files': files,
        'check_workflow': {'current': check_current(project),
                           'confirmed': check_confirmed(project),
                           'materials_ready': materials_ready(project, meta),
                           'confirmation': read_json(project / 'check_confirmation.json')},
        'stages': {stage: file_for(project, stage).is_file() for stage in ('material', 'extract', 'draft', 'check', 'variants', 'review')},
        'progress': {'processed': sum(x.get('status') == 'processed' for x in checkpoint.get('results', {}).values()),
                     'failed': sum(x.get('status') == 'failed' for x in checkpoint.get('results', {}).values()),
                     'material_segments': sum(len(row.get('segments', {})) for row in material_checkpoints)},
        'metrics': {
            'categories': dict(Counter(row.get('web_decision', {}).get('category') or row.get('category', 'other')
                                       for row in candidates if row.get('web_decision', {}).get('decision') != 'rejected')),
            'check_statuses': dict(Counter(row.get('status', 'other') for row in checks)),
            'candidate_count': len(candidates), 'check_count': len(checks),
        },
    }


def execute(project_id: str, stage: str, args: list[str], output: Path):
    job = JOBS[project_id]
    with LOCK:
        job.update(stage=stage, status='running', error=None)
    previous = None
    try:
        resume_draft = (stage == 'draft' and output.is_dir()
                        and not file_for(DATA / project_id, 'draft').is_file())
        if resume_draft:
            args = [*args, '--resume']
        elif stage not in ('extract', 'material') and output.exists():
            archive = output.parent / 'history'
            archive.mkdir(parents=True, exist_ok=True)
            previous = archive / (stage + '-' + uuid.uuid4().hex[:12])
            shutil.move(str(output), str(previous))
        completed = subprocess.run([str(PYTHON), '-B', '-X', 'utf8', *args], cwd=BUSINESS,
                                   capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=3600)
        output.mkdir(parents=True, exist_ok=True)
        (output / 'run.log').write_text((completed.stdout + '\n' + completed.stderr)[-30000:], encoding='utf-8')
        if stage == 'draft' and completed.returncode == 0:
            build_workspace(output)
        if stage == 'extract' and completed.returncode == 0:
            refresh_scoring_standard(DATA / project_id)
        if stage == 'check' and completed.returncode == 0 and file_for(DATA / project_id, 'check').is_file():
            for name in ('issue_actions.json', 'check_confirmation.json'):
                stale = DATA / project_id / name
                if stale.is_file():
                    stale.unlink()
            (DATA / project_id / 'check_snapshot.json').write_text(
                json.dumps({'signature': check_signature(DATA / project_id),
                            'checked_at': datetime.now(timezone.utc).isoformat()}, ensure_ascii=False),
                encoding='utf-8')
        if completed.returncode != 0 and previous and previous.exists():
            failed = previous.parent / (stage + '-failed-' + uuid.uuid4().hex[:12])
            shutil.move(str(output), str(failed))
            shutil.move(str(previous), str(output))
        with LOCK:
            failure = (completed.stderr or completed.stdout)[-1500:]
            if stage == 'draft' and '技术正文未生成' in failure:
                failure = ('AI 技术正文尚未生成，断点已保留。可点击“继续生成预稿”续跑；'
                           '如模型持续失败，可取消“AI 技术草稿”生成普通预稿。')
            job.update(status='complete' if completed.returncode == 0 else 'failed',
                       error=None if completed.returncode == 0 else failure)
    except Exception as exc:
        output.mkdir(parents=True, exist_ok=True)
        (output / 'run.log').write_text(str(exc), encoding='utf-8')
        if previous and previous.exists():
            failed = previous.parent / (stage + '-failed-' + uuid.uuid4().hex[:12])
            shutil.move(str(output), str(failed))
            shutil.move(str(previous), str(output))
        with LOCK:
            job.update(status='failed', error=str(exc))


class Handler(BaseHTTPRequestHandler):
    def send(self, code: int, payload):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        origin = self.headers.get('Origin', '')
        if re.fullmatch(r'http://(?:127\.0\.0\.1|localhost):\d{2,5}', origin):
            self.send_header('Access-Control-Allow-Origin', origin)
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send(200, {})

    def data(self):
        length = int(self.headers.get('Content-Length', '0'))
        if length < 1 or length > MAX_UPLOAD:
            raise ValueError('Request size must be 1 byte to 145 MB')
        return json.loads(self.rfile.read(length))

    def project(self, project_id: str):
        if not re.fullmatch(r'[a-f0-9]{32}', project_id):
            raise ValueError('Invalid project ID')
        path = DATA / project_id
        if not (path / 'project.json').is_file():
            raise FileNotFoundError('Project not found')
        return path

    def do_GET(self):
        try:
            route = urlparse(self.path)
            parts = route.path.strip('/').split('/')
            if route.path == '/api/module3/health':
                return self.send(200, {'status': 'ok', 'api_version': 3,
                                       'business_root_available': BUSINESS.is_dir(),
                                       'python_available': PYTHON.is_file()})
            if route.path == '/api/module3/projects':
                projects = [read_json(path / 'project.json') for path in DATA.iterdir() if (path / 'project.json').is_file()]
                return self.send(200, {'projects': projects})
            if route.path == '/api/module3/library':
                if not CATALOG_DB.is_file():
                    return self.send(200, {'total': 0, 'items': [], 'categories': {}})
                query = parse_qs(route.query).get('q', [''])[0].strip().casefold()
                category = parse_qs(route.query).get('category', [''])[0]
                with sqlite3.connect(CATALOG_DB.as_uri() + '?mode=ro', uri=True) as db:
                    db.row_factory = sqlite3.Row
                    counts = {row['category']: row['n'] for row in db.execute(
                        'SELECT category,count(*) n FROM catalog_cards GROUP BY category')}
                    rows = db.execute('''SELECT c.*,s.original_name,
                        (SELECT group_concat(b.location, '、') FROM catalog_card_blocks cb
                         JOIN catalog_blocks b ON b.id=cb.block_id
                         WHERE cb.card_id=c.id) locations,
                        (SELECT count(*) FROM catalog_card_blocks cb JOIN catalog_blocks b
                         ON b.id=cb.block_id WHERE cb.card_id=c.id AND b.kind LIKE 'ocr_%') ocr_sources
                        FROM catalog_cards c JOIN catalog_sources s ON s.sha256=c.source_sha256
                        ORDER BY c.category,c.title''').fetchall()
                matched = [row for row in rows if (not category or row['category'] == category)
                           and (not query or query in (row['title'] + ' ' + row['summary'] + ' ' +
                                row['subject'] + ' ' + row['fields']).casefold())]
                items = [{'id': row['id'], 'category': row['category'], 'kind': row['kind'],
                          'title': row['title'], 'summary': row['summary'],
                          'subject': row['subject'], 'fields': json.loads(row['fields']),
                          'quote': row['quote'], 'sha256': row['source_sha256'],
                          'source_file': row['original_name'], 'locations': row['locations'] or '',
                          'ocr_sources': row['ocr_sources'],
                          'review_status': row['review_status']} for row in matched[:200]]
                return self.send(200, {'total': len(matched), 'items': items, 'categories': counts})
            if route.path == '/api/module3/library-source':
                digest = parse_qs(route.query).get('sha256', [''])[0]
                if not re.fullmatch(r'[a-f0-9]{64}', digest):
                    return self.send(404, {'error': 'Source not found'})
                if not CATALOG_DB.is_file():
                    return self.send(404, {'error': 'Source not found'})
                with sqlite3.connect(CATALOG_DB.as_uri() + '?mode=ro', uri=True) as db:
                    row = db.execute('SELECT archived_path FROM catalog_sources WHERE sha256=?', (digest,)).fetchone()
                target = Path(row[0]) if row else None
                if not target or not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                    return self.send(404, {'error': 'Source not found'})
                payload = target.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'application/pdf' if target.suffix.lower() == '.pdf' else
                                 'text/plain; charset=utf-8' if target.suffix.lower() == '.txt' else
                                 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
                self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + __import__('urllib.parse', fromlist=['quote']).quote(target.name))
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                return self.wfile.write(payload)
            if len(parts) >= 3 and parts[:2] == ['api', 'module3']:
                project_id = parts[2]
                project = self.project(project_id)
                if len(parts) == 3:
                    return self.send(200, {**summary(project), 'job': JOBS.get(project_id, {'status': 'idle'})})
                if len(parts) == 4 and parts[3] == 'source':
                    kind = parse_qs(route.query).get('kind', ['tender'])[0]
                    meta = read_json(project / 'project.json')
                    if kind == 'tender':
                        target = project / 'tender' / (meta.get('tender_file') or '')
                    elif kind == 'material':
                        stored = parse_qs(route.query).get('stored', [''])[0]
                        if stored not in {x['stored'] for x in meta.get('material_files', [])}:
                            return self.send(404, {'error': 'Material not found'})
                        target = project / 'materials' / stored
                    else:
                        return self.send(404, {'error': 'Unknown source'})
                    if not target.is_file():
                        return self.send(404, {'error': 'Source not found'})
                    payload = target.read_bytes()
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/pdf' if target.suffix.lower() == '.pdf' else
                                     'text/plain; charset=utf-8' if target.suffix.lower() == '.txt' else
                                     'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
                    self.send_header('Content-Disposition', 'inline' if target.suffix.lower() in ('.pdf', '.txt') else 'attachment')
                    self.send_header('Content-Length', str(len(payload)))
                    self.end_headers()
                    return self.wfile.write(payload)
                if len(parts) == 4 and parts[3] == 'download':
                    relative = parse_qs(route.query).get('path', [''])[0]
                    target = (project / relative).resolve()
                    if not target.is_relative_to(project.resolve()) or not target.is_file():
                        return self.send(404, {'error': 'File not found'})
                    payload = target.read_bytes()
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + __import__('urllib.parse', fromlist=['quote']).quote(target.name))
                    self.send_header('Content-Length', str(len(payload)))
                    self.end_headers()
                    return self.wfile.write(payload)
            self.send(404, {'error': 'Unknown endpoint'})
        except Exception as exc:
            self.send(400, {'error': str(exc)})

    def do_POST(self):
        try:
            route = urlparse(self.path).path
            if route == '/api/module3/projects':
                body = self.data()
                name = str(body.get('name', '')).strip()
                if not name or len(name) > 120:
                    raise ValueError('Project name is required (max 120 characters)')
                project_id = uuid.uuid4().hex
                project = DATA / project_id
                project.mkdir()
                meta = {'id': project_id, 'name': name, 'section': str(body.get('section', '')).strip()[:120],
                        'tender_file': None, 'tender_name': None, 'material_files': []}
                (project / 'project.json').write_text(json.dumps(meta, ensure_ascii=False), encoding='utf-8')
                return self.send(201, meta)
            parts = route.strip('/').split('/')
            if len(parts) != 4 or parts[:2] != ['api', 'module3']:
                return self.send(404, {'error': 'Unknown endpoint'})
            project_id, action = parts[2:]
            project = self.project(project_id)
            body = self.data()
            meta = read_json(project / 'project.json')
            if action in ('upload', 'reset-uploads', 'remove-material', 'confirm-check') and JOBS.get(project_id, {}).get('status') in ('queued', 'running'):
                return self.send(409, {'error': '正在处理文件，请完成后再更换'})
            if action == 'reset-uploads':
                return self.send(200, reset_unparsed_uploads(project, meta))
            if action == 'remove-material':
                return self.send(200, remove_material(project, meta, str(body.get('stored') or '')))
            if action == 'confirm-check':
                if not check_current(project):
                    raise ValueError('检查结果已过期，请先重新运行符合性检查')
                checks = (read_json(file_for(project, 'check')) or {}).get('checks', [])
                actions = read_json(project / 'issue_actions.json') or {}
                confirmation = {'signature': check_signature(project),
                                'check_sha256': file_hash(file_for(project, 'check')),
                                'issue_sha256': file_hash(project / 'issue_actions.json'),
                                'confirmed_at': datetime.now(timezone.utc).isoformat(),
                                'checks': len(checks),
                                'still_pending': sum(actions.get(row.get('check_id'), {}).get('verdict', 'pending') == 'pending'
                                                     for row in checks)}
                (project / 'check_confirmation.json').write_text(
                    json.dumps(confirmation, ensure_ascii=False, indent=2), encoding='utf-8')
                return self.send(200, confirmation)
            if action == 'metadata':
                meta['section'] = str(body.get('section', '')).strip()[:120]
                (project / 'project.json').write_text(json.dumps(meta, ensure_ascii=False), encoding='utf-8')
                return self.send(200, meta)
            if action == 'requirement':
                report = read_json(file_for(project, 'extract'))
                key = str(body.get('key', ''))
                row = next((x for x in (report or {}).get('candidates', []) if candidate_key(x) == key), None)
                if row is None:
                    raise ValueError('Requirement not found')
                decision = body.get('decision')
                if decision not in ('pending', 'accepted', 'rejected', 'edited'):
                    raise ValueError('Invalid decision')
                category = str(body.get('category') or row['category'])
                text = str(body.get('text') or row['text']).strip()
                if category not in ('qualification', 'scoring', 'rejection') or not text or len(text) > 4000:
                    raise ValueError('Invalid requirement content')
                decisions = read_json(project / 'requirement_decisions.json') or {}
                if decision == 'pending':
                    decisions.pop(key, None)
                else:
                    decisions[key] = {'decision': decision, 'category': category, 'text': text}
                (project / 'requirement_decisions.json').write_text(json.dumps(decisions, ensure_ascii=False), encoding='utf-8')
                refresh_scoring_standard(project)
                return self.send(200, {'key': key, 'decision': decisions.get(key, {'decision': 'pending'})})
            if action == 'draft-workspace':
                if JOBS.get(project_id, {}).get('status') in ('queued', 'running'):
                    return self.send(409, {'error': '组稿运行中，请稍后修改'})
                draft_dir = project / 'draft'
                plan = read_workspace(draft_dir)
                if plan is None:
                    raise ValueError('请先生成预稿')
                if (draft_dir / '初稿').exists():
                    raise ValueError('初稿已生成；如需重写，请重新生成预稿')
                changed = update_workspace(plan, str(body.get('operation', '')), body)
                save_workspace(draft_dir, plan)
                return self.send(200, {'changed': changed})
            if action == 'finalize-draft':
                if JOBS.get(project_id, {}).get('status') in ('queued', 'running'):
                    return self.send(409, {'error': '组稿运行中，请稍后生成'})
                draft_dir = project / 'draft'
                plan = read_workspace(draft_dir)
                if plan is None:
                    raise ValueError('请先生成预稿')
                if (draft_dir / '初稿').exists():
                    raise ValueError('初稿已生成；如需重写，请重新生成预稿')
                output = render_workspace(draft_dir, plan)
                return self.send(200, {'files': [path.name for path in output.glob('*.docx')]})
            if action == 'issue':
                if not check_current(project):
                    raise ValueError('检查结果已过期，请重新运行符合性检查')
                report = read_json(file_for(project, 'check'))
                check_id = str(body.get('check_id', ''))
                if check_id not in {row.get('check_id') for row in (report or {}).get('checks', [])}:
                    raise ValueError('Check item not found')
                status = body.get('status')
                if status not in ('open', 'resolved'):
                    raise ValueError('Invalid issue status')
                verdict = str(body.get('verdict') or 'pending')
                if verdict not in ('pending', 'pass', 'fail', 'insufficient', 'not_applicable'):
                    raise ValueError('Invalid human verdict')
                if status == 'resolved' and verdict == 'pending':
                    raise ValueError('请先选择人工结论')
                if status == 'open':
                    verdict = 'pending'
                owner = str(body.get('owner', '')).strip()[:120]
                note = str(body.get('note', '')).strip()[:2000]
                if verdict in ('pass', 'fail', 'not_applicable') and not note:
                    raise ValueError('人工结论需要填写依据')
                actions = read_json(project / 'issue_actions.json') or {}
                actions[check_id] = {'status': status, 'verdict': verdict, 'owner': owner, 'note': note}
                (project / 'issue_actions.json').write_text(json.dumps(actions, ensure_ascii=False), encoding='utf-8')
                return self.send(200, {'check_id': check_id, **actions[check_id]})
            if action == 'score':
                report = read_json(file_for(project, 'review'))
                finding_id = str(body.get('id', ''))
                finding = next((x for x in (report or {}).get('findings', []) if x.get('id') == finding_id), None)
                if finding is None:
                    raise ValueError('Score item not found')
                reviewer = str(body.get('reviewer', '')).strip()[:120]
                reason = str(body.get('reason', '')).strip()[:2000]
                score = body.get('score')
                if not reviewer or not reason or isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= finding['max_score']:
                    raise ValueError('Score, reviewer and reason are required')
                overrides = read_json(project / 'review_overrides.json') or {'scores': {}}
                overrides.setdefault('scores', {})[finding_id] = {'score': score, 'reviewer': reviewer, 'reason': reason}
                (project / 'review_overrides.json').write_text(json.dumps(overrides, ensure_ascii=False), encoding='utf-8')
                return self.send(200, {'id': finding_id, 'status': 'saved'})
            if action == 'upload':
                import base64
                kind = body.get('kind')
                original = Path(str(body.get('name', ''))).name
                suffix = Path(original).suffix.lower()
                if kind not in ('tender', 'material') or suffix not in ('.pdf', '.docx', '.txt'):
                    raise ValueError('Supported files: PDF, DOCX, TXT')
                if kind == 'tender' and suffix != '.pdf':
                    raise ValueError('Tender must be a PDF')
                if kind == 'tender' and ((project / 'extract').exists() or any(
                        file_for(project, stage).is_file()
                        for stage in ('draft', 'check', 'variants', 'review'))):
                    raise ValueError('招标文件已有提取结果；请在新项目使用另一份招标文件')
                content = base64.b64decode(body.get('content', ''), validate=True)
                if not content or len(content) > 100 * 1024 * 1024:
                    raise ValueError('File size must be 1 byte to 100 MB')
                if kind == 'material':
                    incoming_hash = hashlib.sha256(content).digest()
                    for entry in meta.get('material_files', []):
                        existing = project / 'materials' / entry['stored']
                        if existing.is_file() and existing.stat().st_size == len(content) and (
                                hashlib.sha256(existing.read_bytes()).digest() == incoming_hash):
                            return self.send(200, {**meta, 'duplicate_ignored': original})
                folder = project / ('tender' if kind == 'tender' else 'materials')
                folder.mkdir(exist_ok=True)
                name = uuid.uuid4().hex + suffix
                (folder / name).write_bytes(content)
                if kind == 'tender':
                    old_tender = meta.get('tender_file')
                    meta['tender_file'] = name
                    meta['tender_name'] = original
                    if old_tender:
                        remove_uploaded(project, 'tender', old_tender)
                else:
                    meta['material_files'].append({'name': original, 'stored': name})
                (project / 'project.json').write_text(json.dumps(meta, ensure_ascii=False), encoding='utf-8')
                return self.send(200, meta)
            if JOBS.get(project_id, {}).get('status') == 'running':
                return self.send(409, {'error': 'A task is already running'})
            bid = BUSINESS / '03_AGENT/local_service_bid_01'
            report = reviewed_report(project) if action not in ('extract', 'material') else file_for(project, 'extract')
            if action == 'material':
                if not meta.get('material_files'):
                    raise ValueError('请先上传企业材料')
                subject = str(body.get('subject', '')).strip()
                if len(subject) > 120:
                    raise ValueError('企业主体最多120字')
                output = project / 'material_ingest'
                args = [str(ROOT / 'modules/module-3/backend/material_ingest.py'),
                        '--project', str(project), '--business', str(BUSINESS),
                        '--subject', subject, '--output', str(output),
                        '--database', str(CATALOG_DB), '--archive', str(CATALOG_ARCHIVE)]
            elif action == 'extract':
                if not meta.get('tender_file'):
                    raise ValueError('Upload tender PDF first')
                args = [str(bid / 'tender_text_extract_321.py'), '--pdf', str(project / 'tender' / meta['tender_file']),
                        '--out', str(project / 'extract'), '--max-pages', str(int(body.get('max_pages') or 0))]
                if body.get('plan_only'):
                    args.append('--plan-only')
                output = project / 'extract'
            elif action == 'draft':
                if not report.is_file():
                    raise ValueError('Run extraction first')
                if not check_confirmed(project):
                    raise ValueError('请先完成并确认本次符合性检查')
                args = [str(bid / 'bid_content_engine_322.py'), '--report', str(report),
                        '--source-pdf', str(project / 'tender' / meta['tender_file']),
                        '--history-database', str(CATALOG_DB),
                        '--materials-dir', str(project / 'materials'), '--project-root', str(BUSINESS),
                        '--output', str(project / 'draft')]
                if body.get('ai'):
                    args.append('--ai')
                output = project / 'draft'
            elif action == 'check':
                if not report.is_file():
                    raise ValueError('Run extraction first')
                if not materials_ready(project, meta):
                    raise ValueError('请先提取当前全部企业材料')
                args = [str(ROOT / 'modules/module-3/backend/material_precheck.py'),
                        '--report', str(report), '--database', str(CATALOG_DB),
                        '--project-id', project_id, '--business', str(BUSINESS),
                        '--output', str(project / 'check')]
                if body.get('ai'):
                    args.append('--ai')
                output = project / 'check'
            elif action == 'variants':
                if not (project / 'draft/初稿/3.2.2-生成清单.json').is_file():
                    raise ValueError('请先审核预稿并生成初稿')
                args = [str(bid / 'tender_variant_324.py'), '--baseline', str(project / 'draft/初稿'),
                        '--report', str(report), '--output', str(project / 'variants')]
                output = project / 'variants'
            elif action == 'review':
                matrix = project / 'extract/3.2.1-技术评分矩阵.json'
                if not matrix.is_file():
                    refresh_scoring_standard(project)
                if not matrix.is_file() or not (project / 'draft/初稿/3.2.2-生成清单.json').is_file():
                    raise ValueError('请先审核预稿并生成初稿')
                args = [str(bid / 'tender_review_33.py'), '--report', str(report), '--matrix', str(matrix),
                        '--submission', str(project / 'draft/初稿'), '--output', str(project / 'review')]
                overrides = project / 'review_overrides.json'
                if overrides.is_file():
                    args.extend(['--overrides', str(overrides)])
                previous = file_for(project, 'review')
                if previous.is_file():
                    history = project / 'history'
                    history.mkdir(parents=True, exist_ok=True)
                    snapshot = history / ('review-' + uuid.uuid4().hex[:12] + '.json')
                    shutil.copy2(previous, snapshot)
                    args.extend(['--previous-review', str(snapshot)])
                output = project / 'review'
            else:
                return self.send(404, {'error': 'Unknown action'})
            JOBS[project_id] = {'status': 'queued', 'stage': action, 'error': None}
            threading.Thread(target=execute, args=(project_id, action, args, output), daemon=True).start()
            self.send(202, JOBS[project_id])
        except Exception as exc:
            self.send(400, {'error': str(exc)})


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=9103)
    args = parser.parse_args()
    print(f'Module 3 API: http://127.0.0.1:{args.port}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
