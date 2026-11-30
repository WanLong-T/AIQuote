"""G08: versioned material inventory; registration is not evidence verification."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from uuid import uuid4


PURPOSES = {'bid_document', 'enterprise_certificate', 'personnel_certificate',
            'performance_contract', 'authorization', 'financial_record',
            'quotation', 'other'}
SUBJECT_KINDS = {'bidder', 'person', 'consortium_member', 'manufacturer', 'other'}
FORMATS = {'.txt': 'txt', '.docx': 'docx', '.pdf': 'pdf', '.png': 'image',
           '.jpg': 'image', '.jpeg': 'image', '.tif': 'image',
           '.tiff': 'image', '.bmp': 'image'}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode('utf-8')).hexdigest()


def nonempty(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name}须为非空文字')


def file_hash(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def identify(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError('材料须为普通文件')
    format_name = FORMATS.get(path.suffix.lower())
    if format_name is None:
        raise ValueError('仅登记TXT、DOCX、PDF及常见图片文件')
    with path.open('rb') as stream:
        header = stream.read(8)
    if format_name == 'pdf' and not header.startswith(b'%PDF-'):
        raise ValueError('PDF文件头无效')
    if format_name == 'docx' and not header.startswith(b'PK'):
        raise ValueError('DOCX文件头无效')
    if path.stat().st_size == 0:
        raise ValueError('不能登记空文件')
    return path, format_name


def validate_metadata(metadata, manifest):
    if not isinstance(metadata, dict) or set(metadata) != {
            'purpose', 'subject', 'section_ids', 'source_version', 'note'}:
        raise ValueError('元数据须包含purpose、subject、section_ids、source_version、note')
    if metadata['purpose'] not in PURPOSES:
        raise ValueError('材料用途无效')
    subject = metadata['subject']
    if not isinstance(subject, dict) or set(subject) != {'kind', 'id'} or subject['kind'] not in SUBJECT_KINDS:
        raise ValueError('材料主体结构无效')
    nonempty(subject['id'], '主体ID')
    sections = metadata['section_ids']
    if not isinstance(sections, list) or not sections or len(sections) != len(set(sections)) or any(
            not isinstance(x, str) or not x.strip() for x in sections):
        raise ValueError('section_ids须为不重复的非空文字数组')
    if manifest['section_id'] not in sections:
        raise ValueError('材料未声明适用于当前标段')
    nonempty(metadata['source_version'], '文件来源版本')
    if not isinstance(metadata['note'], str):
        raise ValueError('note须为文字')
    return metadata


def empty(project_id, section_id, round_id):
    for name, value in (('project_id', project_id), ('section_id', section_id), ('round_id', round_id)):
        nonempty(value, name)
    return {'schema_version': 1, 'stage': 'G08', 'project_id': project_id,
            'section_id': section_id, 'round_id': round_id, 'revision': 1,
            'records': [], 'note': '仅固定文件身份及归属；不证明文件真实性、内容完整或资格符合。'}


def validate(manifest):
    if not isinstance(manifest, dict) or manifest.get('schema_version') != 1 or manifest.get('stage') != 'G08':
        raise ValueError('须为G08 schema_version=1清单')
    if set(manifest) != {'schema_version', 'stage', 'project_id', 'section_id',
                         'round_id', 'revision', 'records', 'note'}:
        raise ValueError('G08顶层结构无效')
    for name in ('project_id', 'section_id', 'round_id'):
        nonempty(manifest[name], name)
    if type(manifest['revision']) is not int or manifest['revision'] < 1 or not isinstance(manifest['records'], list):
        raise ValueError('G08修订号或记录结构无效')
    identities, versions = set(), {}
    expected = {'id', 'material_id', 'version', 'supersedes', 'file_path', 'filename',
                'format', 'bytes', 'sha256', 'purpose', 'subject', 'section_ids',
                'source_version', 'note', 'registered_at'}
    for row in manifest['records']:
        if not isinstance(row, dict) or set(row) != expected:
            raise ValueError('G08记录结构无效')
        if row['id'] in identities or row['id'] != f"{row.get('material_id')}-V{row.get('version')}":
            raise ValueError('G08记录ID无效或重复')
        identities.add(row['id'])
        nonempty(row['material_id'], 'material_id')
        if type(row['version']) is not int or row['version'] < 1:
            raise ValueError('材料版本号无效')
        if row['format'] not in set(FORMATS.values()) or row['format'] != FORMATS.get(Path(row['file_path']).suffix.lower()):
            raise ValueError('材料格式与路径不符')
        if type(row['bytes']) is not int or row['bytes'] < 1 or not isinstance(row['sha256'], str) or len(row['sha256']) != 64 or any(
                c not in '0123456789abcdef' for c in row['sha256']):
            raise ValueError('材料大小或SHA-256无效')
        validate_metadata({key: row[key] for key in ('purpose', 'subject', 'section_ids',
                                                     'source_version', 'note')}, manifest)
        versions.setdefault(row['material_id'], []).append(row)
    for rows in versions.values():
        rows.sort(key=lambda row: row['version'])
        for i, row in enumerate(rows):
            if row['version'] != i + 1 or row['supersedes'] != (rows[i-1]['id'] if i else None):
                raise ValueError('材料版本链不连续')
    return manifest


def add(manifest, file_path, metadata, material_id=None):
    validate(manifest)
    validate_metadata(metadata, manifest)
    path, format_name = identify(file_path)
    updated = deepcopy(manifest)
    previous = None
    if material_id is not None:
        previous_rows = [r for r in updated['records'] if r['material_id'] == material_id]
        if not previous_rows:
            raise ValueError('待换版的material_id不存在')
        previous = max(previous_rows, key=lambda row: row['version'])
        if previous['purpose'] != metadata['purpose'] or previous['subject'] != metadata['subject']:
            raise ValueError('换版不得改变材料用途或主体；请登记新材料')
    else:
        material_id = 'MAT-' + uuid4().hex
    sha256 = file_hash(path)
    if previous and previous['sha256'] == sha256:
        raise ValueError('文件内容未变化；无需建立新版本')
    if previous is None and any(row['sha256'] == sha256 and row['purpose'] == metadata['purpose'] and
                                row['subject'] == metadata['subject'] and
                                row['section_ids'] == metadata['section_ids'] for row in updated['records']):
        raise ValueError('相同主体、用途和标段的同一文件已登记')
    version = previous['version'] + 1 if previous else 1
    record = {'id': f'{material_id}-V{version}', 'material_id': material_id,
              'version': version, 'supersedes': previous['id'] if previous else None,
              'file_path': str(path), 'filename': path.name, 'format': format_name,
              'bytes': path.stat().st_size, 'sha256': sha256,
              **deepcopy(metadata), 'registered_at': datetime.now(timezone.utc).isoformat()}
    updated['records'].append(record)
    updated['revision'] += 1
    validate(updated)
    return updated, record


def integrity(manifest):
    validate(manifest)
    rows = []
    for row in manifest['records']:
        path = Path(row['file_path'])
        if not path.is_file():
            status = 'missing'
        elif path.stat().st_size != row['bytes'] or file_hash(path) != row['sha256']:
            status = 'changed'
        else:
            status = 'match'
        rows.append({'id': row['id'], 'status': status, 'file_path': row['file_path']})
    return {'manifest_sha256': digest(manifest), 'records': len(rows),
            'all_files_match': all(row['status'] == 'match' for row in rows),
            'files': rows}


def summary(manifest):
    validate(manifest)
    return {'revision': manifest['revision'], 'records': len(manifest['records']),
            'materials': len({r['material_id'] for r in manifest['records']}),
            'project_id': manifest['project_id'], 'section_id': manifest['section_id'],
            'round_id': manifest['round_id']}
