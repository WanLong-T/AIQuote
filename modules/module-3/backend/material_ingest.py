"""Enterprise material cards with local OCR, model extraction, and source links."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

CATEGORIES = {'company', 'personnel', 'performance', 'technical', 'commercial', 'credit'}
KINDS = {'fact', 'evidence', 'content', 'template'}
SYSTEM = '''你整理中国工程投标企业材料。输入是连续的正文、表格和图片OCR块。只记录材料实际表达的企业事实、证明或可复用的技术/商务内容。招标要求摘录、空表格、目录、填写说明和单独标题不能作为企业事实。
仅返回JSON对象，字段cards为数组。每项含category(company|personnel|performance|technical|commercial|credit)、kind(fact|evidence|content|template)、title、summary、subject、fields、source_ids、quote。fields是原文可见字段名到字段值的对象。source_ids必须引用输入块ID，quote必须是其中一个块内连续的原文。技术方案归technical/content；证照、合同、学历等归evidence或fact。不得把承诺当成证书，不得判断证书有效或本次投标合格。一个块可支持多项事实。无可用内容返回空数组。每批最多8张卡。'''


def sha256(path: Path) -> str:
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(part)
    return value.hexdigest()


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def connect(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript('''
    CREATE TABLE IF NOT EXISTS catalog_sources (
      sha256 TEXT PRIMARY KEY, archived_path TEXT NOT NULL, original_name TEXT NOT NULL,
      subject TEXT NOT NULL, project_id TEXT NOT NULL, coverage TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS catalog_blocks (
      id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, location TEXT NOT NULL,
      kind TEXT NOT NULL, text TEXT NOT NULL, quality TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS catalog_cards (
      id TEXT PRIMARY KEY, category TEXT NOT NULL, kind TEXT NOT NULL,
      title TEXT NOT NULL, summary TEXT NOT NULL, subject TEXT NOT NULL,
      fields TEXT NOT NULL, quote TEXT NOT NULL, source_sha256 TEXT NOT NULL,
      review_status TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS catalog_card_blocks (
      card_id TEXT NOT NULL, block_id TEXT NOT NULL,
      PRIMARY KEY(card_id,block_id));
    CREATE TABLE IF NOT EXISTS logical_components (
      id TEXT PRIMARY KEY, payload TEXT NOT NULL, active INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS catalog_category ON catalog_cards(category);
    ''')
    return db


def parse_material(path: Path, digest: str, business: Path, ocr_budget: int):
    sys.path[:0] = [str(business / '03_AGENT/local_service_bid_01'),
                    str(business / '01_LOCAL/local_service_compliance_01')]
    from local_tool_bid_parse_01 import parse_file
    from local_tool_material_parse_01 import _ocr_docx_images, _ocr_pdf_missing, _relink
    record_id = 'M3-' + digest[:24]
    parsed = parse_file(path, path.suffix.lower(), record_id, 1, digest)
    blocks = parsed['chunks']
    gaps = list(parsed['coverage'].get('unparsed', []))
    ocr_report = {}
    record = {'file_path': str(path), 'id': record_id, 'version': 1,
              'sha256': digest, 'format': path.suffix.lower().lstrip('.')}
    if path.suffix.lower() == '.docx':
        # Reuse G09's key-image plan across all enterprise evidence families.
        # The plan scans labeled groups first and records skipped placements.
        evidence_hints = [{'text': text} for text in (
            '营业执照统一社会信用代码', '准入备案证书', '财务审计资产',
            '信用失信查询', '业绩合同', '项目负责人人员学历社保')]
        added, image_gaps, ocr_report = _ocr_docx_images(
            record, None, 'chi_sim+eng', chunks_for_plan=blocks,
            requirements=evidence_hints, image_budget=ocr_budget, ocr_engine='rapidocr')
        blocks.extend(added)
        _relink(blocks)
        gaps = [x for x in gaps if x.get('location') != '嵌入图片'] + image_gaps
    elif path.suffix.lower() == '.pdf':
        added, image_gaps = _ocr_pdf_missing(record, blocks, None, 'chi_sim+eng', 'rapidocr')
        blocks.extend(added)
        gaps.extend(image_gaps)
    ocr_count = sum(row['kind'].startswith('ocr_') for row in blocks)
    return blocks, {'status': 'partial' if gaps else 'complete', 'gaps': gaps,
                    'text_blocks': len(blocks) - ocr_count, 'ocr_blocks': ocr_count,
                    'ocr': ocr_report}


def segments(blocks, limit=3600):
    current, size = [], 0
    for block in blocks:
        content = str(block.get('text') or '').strip()
        for start in range(0, len(content), 2500):
            piece = content[start:start + 2500]
            if current and size + len(piece) > limit:
                yield current
                current, size = [], 0
            current.append({'id': block['chunk_id'], 'location': block['location'],
                            'kind': block['kind'], 'text': piece})
            size += len(piece)
    if current:
        yield current


def detect_subject(blocks):
    """Use explicit bidder labels only; never guess from a tender issuer name."""
    pattern = re.compile(
        r'(?:投标人|供应商|企业名称|单位名称)\s*[（(]?[：:]\s*'
        r'([^\n|：:]{4,80}?(?:股份有限公司|有限责任公司|有限公司))')
    for block in blocks[:160]:
        match = pattern.search(str(block.get('text') or ''))
        if match:
            return match.group(1).strip('（）() \t')
    return '待识别企业'


def validate_cards(response, segment, digest, subject):
    rows = response.get('cards')
    if not isinstance(rows, list) or len(rows) > 8:
        raise ValueError('AI卡片数量或结构无效')
    by_id = {row['id']: row for row in segment}
    cards = []
    for row in rows:
        if not isinstance(row, dict) or row.get('category') not in CATEGORIES or row.get('kind') not in KINDS:
            raise ValueError('AI卡片类别无效')
        title, summary, quote = (str(row.get(key) or '').strip() for key in ('title', 'summary', 'quote'))
        ids, fields = row.get('source_ids'), row.get('fields')
        if (not title or not summary or not quote or not isinstance(ids, list) or not ids
                or not isinstance(fields, dict) or any(key not in by_id for key in ids)
                or not any(re.sub(r'\s+', '', quote) in re.sub(r'\s+', '', by_id[key]['text']) for key in ids)):
            raise ValueError('AI卡片缺少可定位的原文依据')
        clean_fields = {str(k)[:80]: str(v)[:500] for k, v in fields.items()
                        if isinstance(k, str) and isinstance(v, (str, int, float))}
        identity = hashlib.sha256((digest + '|' + row['category'] + '|' + title + '|' + quote).encode()).hexdigest()[:24]
        cards.append({'id': 'MC-' + identity, 'category': row['category'],
                      'kind': row['kind'], 'title': title[:200], 'summary': summary[:1200],
                      'subject': str(row.get('subject') or subject)[:200], 'fields': clean_fields,
                      'quote': quote[:1600], 'source_ids': list(dict.fromkeys(ids))})
    return cards


def screen_cards(response, segment, digest, subject):
    """Keep independently grounded cards and record rejected model output."""
    rows = response.get('cards')
    if not isinstance(rows, list) or len(rows) > 8:
        raise ValueError('AI卡片数量或结构无效')
    accepted, rejected = [], []
    for index, row in enumerate(rows):
        try:
            accepted.extend(validate_cards({'cards': [row]}, segment, digest, subject))
        except (ValueError, TypeError, KeyError) as error:
            rejected.append({'index': index, 'reason': str(error),
                             'title': str(row.get('title', ''))[:120] if isinstance(row, dict) else ''})
    return accepted, rejected


def extract_cards(blocks, digest, subject, config, checkpoint: Path):
    from local_tool_model_connect_01 import request_json, ModelRequestError
    state = json.loads(checkpoint.read_text(encoding='utf-8')) if checkpoint.is_file() else {}
    block_fingerprint = hashlib.sha256(json.dumps(
        [(row['chunk_id'], row.get('text')) for row in blocks],
        ensure_ascii=False).encode()).hexdigest()
    if (state.get('sha256') != digest or state.get('model') != config['model']
            or state.get('subject') != subject or state.get('schema') != 1
            or state.get('block_fingerprint') != block_fingerprint):
        state = {'sha256': digest, 'model': config['model'],
                 'subject': subject, 'schema': 1,
                 'block_fingerprint': block_fingerprint, 'segments': {}}
    batches = list(segments(blocks))
    def analyze(batch, depth=0):
        try:
            response = request_json(config, SYSTEM, json.dumps(
                {'enterprise_subject': subject, 'blocks': batch}, ensure_ascii=False))
            cards, rejected = screen_cards(response, batch, digest, subject)
            if len(cards) < 8:
                return cards, rejected, []
            failure = {'code': 'card_limit', 'reason': '单段达到卡片上限，完整性待核'}
        except ModelRequestError as error:
            failure = {'code': error.code, 'reason': str(error)}
            if error.code != 'response_incomplete':
                return [], [], [{**failure, 'source_ids': list(dict.fromkeys(row['id'] for row in batch))}]
        if depth >= 4:
            return (cards if failure['code'] == 'card_limit' else []), (rejected if failure['code'] == 'card_limit' else []), [{**failure, 'source_ids': list(dict.fromkeys(row['id'] for row in batch))}]
        if len(batch) > 1:
            half = len(batch) // 2
            left, right = batch[:half], batch[half:]
        elif len(batch[0]['text']) >= 300:
            point = len(batch[0]['text']) // 2
            left = [{**batch[0], 'text': batch[0]['text'][:point]}]
            right = [{**batch[0], 'text': batch[0]['text'][point:]}]
        else:
            return (cards if failure['code'] == 'card_limit' else []), (rejected if failure['code'] == 'card_limit' else []), [{**failure, 'source_ids': [batch[0]['id']]}]
        left_cards, left_rejected, left_failed = analyze(left, depth + 1)
        right_cards, right_rejected, right_failed = analyze(right, depth + 1)
        return (left_cards + right_cards, left_rejected + right_rejected,
                left_failed + right_failed)

    for number, batch in enumerate(batches, 1):
        key = str(number)
        if key in state['segments'] and key not in state.get('failed_segments', {}):
            continue
        started = time.monotonic()
        print(f'AI整理 {number}/{len(batches)}：开始', flush=True)
        cards, rejected, failed = analyze(batch)
        state['segments'][key] = cards
        if rejected:
            state.setdefault('rejected_cards', {})[key] = rejected
        if failed:
            state.setdefault('failed_segments', {})[key] = failed
        else:
            state.setdefault('failed_segments', {}).pop(key, None)
        write_json(checkpoint, state)
        print(f'AI整理 {number}/{len(batches)}：{len(cards)} 张卡，{len(rejected)} 张引文待核，{len(failed)} 段未覆盖，耗时 {time.monotonic()-started:.1f} 秒', flush=True)
    cards = {}
    for rows in state['segments'].values():
        for card in rows:
            if card['id'] in cards:
                cards[card['id']]['source_ids'] = list(dict.fromkeys(cards[card['id']]['source_ids'] + card['source_ids']))
            else:
                cards[card['id']] = card
    return (list(cards.values()), len(batches), state.get('rejected_cards', {}),
            state.get('failed_segments', {}))


def store_file(database, archive_dir, path, digest, project_id, name, subject, blocks, coverage, cards):
    archive_dir.mkdir(parents=True, exist_ok=True)
    archived = archive_dir / (digest + path.suffix.lower())
    if archived.is_file():
        if sha256(archived) != digest:
            raise ValueError('归档文件哈希冲突')
    else:
        temporary = archive_dir / (digest + '.incoming')
        shutil.copyfile(path, temporary)
        if sha256(temporary) != digest:
            temporary.unlink()
            raise ValueError('归档文件校验失败')
        temporary.replace(archived)
    locations = {row['chunk_id']: row['location'] for row in blocks}
    block_texts = {row['chunk_id']: str(row.get('text') or '') for row in blocks}
    with closing(connect(database)) as db, db:
        db.execute('INSERT OR REPLACE INTO catalog_sources VALUES (?,?,?,?,?,?)',
                   (digest, str(archived), name, subject, project_id,
                    json.dumps(coverage, ensure_ascii=False)))
        previous = [row[0] for row in db.execute(
            'SELECT id FROM catalog_cards WHERE source_sha256=?', (digest,))]
        for identity in previous:
            db.execute('DELETE FROM catalog_card_blocks WHERE card_id=?', (identity,))
            db.execute('DELETE FROM logical_components WHERE id=?', (identity,))
        db.execute('DELETE FROM catalog_cards WHERE source_sha256=?', (digest,))
        db.execute('DELETE FROM catalog_blocks WHERE sha256=?', (digest,))
        for block in blocks:
            db.execute('INSERT OR IGNORE INTO catalog_blocks VALUES (?,?,?,?,?,?)',
                       (block['chunk_id'], digest, block['location'], block['kind'],
                        str(block.get('text') or ''),
                        json.dumps(block.get('details', {}).get('ocr_quality') or {}, ensure_ascii=False)))
        for card in cards:
            db.execute('INSERT OR REPLACE INTO catalog_cards VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (card['id'], card['category'], card['kind'], card['title'], card['summary'],
                        card['subject'], json.dumps(card['fields'], ensure_ascii=False), card['quote'],
                        digest, 'ai_candidate'))
            for block_id in card['source_ids']:
                db.execute('INSERT OR IGNORE INTO catalog_card_blocks VALUES (?,?)', (card['id'], block_id))
            content_kind = ('technical_content' if card['category'] == 'technical' else
                            'bid_response' if card['category'] == 'commercial' else 'enterprise_material')
            reusable_text = ('\n'.join(block_texts.get(key, '') for key in card['source_ids'])
                             if card['category'] == 'technical' and card['kind'] == 'content'
                             else card['summary'] + '\n' + card['quote'])
            payload = {'id': card['id'], 'title': card['title'],
                       'text': reusable_text[:20000],
                       'content_kind': content_kind, 'topics': [card['category']],
                       'review_status': 'ai_candidate', 'evidence_status': 'historical_submission_only',
                       'source_refs': [{'sha256': digest, 'chunk_id': key,
                                       'location': locations.get(key, '')} for key in card['source_ids']]}
            db.execute('INSERT OR REPLACE INTO logical_components VALUES (?,?,1)',
                       (card['id'], json.dumps(payload, ensure_ascii=False)))
    return archived


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--business', required=True, type=Path)
    parser.add_argument('--subject', required=True)
    parser.add_argument('--database', required=True, type=Path)
    parser.add_argument('--archive', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--ocr-budget', type=int, default=40)
    args = parser.parse_args()
    project = args.project.resolve(strict=True)
    meta = json.loads((project / 'project.json').read_text(encoding='utf-8'))
    subject = args.subject.strip()
    if args.ocr_budget < 1:
        raise ValueError('OCR预算无效')
    sys.path.insert(0, str(args.business / '03_AGENT/local_service_document_01'))
    from local_tool_model_connect_01 import load_config
    config = load_config(args.business / '03_AGENT/local_service_document_01/local_data_config_01/local_model_connection_01.json')
    entries = meta.get('material_files', [])
    if not entries:
        raise ValueError('请先上传企业材料')
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for entry in entries:
        path = project / 'materials' / entry['stored']
        if not path.is_file() or path.suffix.lower() not in ('.docx', '.pdf', '.txt'):
            raise ValueError('企业材料文件不存在或类型不支持')
        digest = sha256(path)
        cache = args.output / ('parsed-' + digest[:16] + '.json')
        parsed = json.loads(cache.read_text(encoding='utf-8')) if cache.is_file() else None
        if (parsed and parsed.get('sha256') == digest
                and parsed.get('ocr_budget') == args.ocr_budget
                and parsed.get('schema') == 1):
            blocks, coverage = parsed['blocks'], parsed['coverage']
            print(f'复用文字与OCR缓存：{len(blocks)} 个片段', flush=True)
        else:
            started = time.monotonic()
            blocks, coverage = parse_material(path, digest, args.business, args.ocr_budget)
            write_json(cache, {'schema': 1, 'sha256': digest,
                               'ocr_budget': args.ocr_budget,
                               'blocks': blocks, 'coverage': coverage})
            print(f'文字与OCR完成：{len(blocks)} 个片段，耗时 {time.monotonic()-started:.1f} 秒', flush=True)
        if not blocks:
            raise ValueError(f'{entry["name"]}没有可解析文字或图片OCR结果')
        file_subject = subject or detect_subject(blocks)
        cards, calls, rejected, failed = extract_cards(blocks, digest, file_subject, config,
                                     args.output / ('checkpoint-' + digest[:16] + '.json'))
        archived = store_file(args.database, args.archive, path, digest, meta['id'],
                              entry['name'], file_subject, blocks, coverage, cards)
        results.append({'name': entry['name'], 'stored': entry['stored'], 'sha256': digest,
                        'subject': file_subject,
                        'archived_path': str(archived), 'chunks': len(blocks),
                        'ocr_blocks': coverage['ocr_blocks'], 'coverage': coverage,
                        'cards': len(cards), 'ai_calls': calls, 'new_components': len(cards),
                        'rejected_cards': rejected, 'failed_segments': failed})
    report = {'status': 'partial' if any(row['rejected_cards'] or row['failed_segments'] for row in results) else 'complete',
              'project_id': meta['id'],
              'subject': subject or (results[0]['subject'] if results else ''),
              'files': results, 'file_count': len(results),
              'new_components': sum(row['cards'] for row in results)}
    write_json(args.output / '材料提取与入库.json', report)
    print(json.dumps({'file_count': len(results), 'cards': report['new_components'],
                      'ocr_blocks': sum(row['ocr_blocks'] for row in results)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
