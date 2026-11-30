"""G09: parse registered materials into source-bound chunks and coverage gaps."""
from copy import deepcopy
from difflib import SequenceMatcher
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

from local_tool_material_registry_01 import digest, file_hash, validate as validate_manifest


AGENT_DIR = Path(__file__).resolve().parents[2] / '03_AGENT' / 'local_service_bid_01'
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))
from local_tool_bid_parse_01 import parse_file  # noqa: E402


PARSER_VERSION = 'G09-1.5.0'
_RAPID_ENGINE = None
PDF_PAGE = re.compile(r'^PDF第(\d+)页$')
REL_NS = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
WORD_NS = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def _tsv_text(data):
    """Keep lines and word locations while deriving an OCR quality signal."""
    if not data.startswith('level\tpage_num\t'):
        raise ValueError('invalid_tsv')
    lines, confidences = {}, []
    for raw in data.splitlines()[1:]:
        fields = raw.split('\t', 11)
        if len(fields) != 12 or fields[0] != '5' or not fields[11].strip():
            continue
        word = fields[11].strip()
        line = tuple(fields[1:5])
        lines.setdefault(line, []).append(word)
        try:
            confidence = float(fields[10])
            if confidence >= 0:
                confidences.append((confidence, len(word)))
        except ValueError:
            pass
    def join(words):
        result = words[0]
        for word in words[1:]:
            space = ' ' if result[-1:].isascii() and result[-1:].isalnum() and (
                word[:1].isascii() and word[:1].isalnum()) else ''
            result += space + word
        return result
    text = '\n'.join(join(words) for words in lines.values())
    weight = sum(length for _, length in confidences)
    score = round(sum(conf * length for conf, length in confidences) / weight, 2) if weight else None
    return text, score


def _ocr_pass(executable, image, language, psm):
    try:
        completed = subprocess.run([str(executable), str(image), 'stdout', '-l', language,
                                    '--psm', str(psm), '-c', 'tessedit_create_tsv=1'],
                                   capture_output=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, None, type(error).__name__
    if completed.returncode:
        return None, None, f'exit_code_{completed.returncode}'
    try:
        text, confidence = _tsv_text(completed.stdout.decode('utf-8-sig'))
        return text.strip(), confidence, None
    except (UnicodeDecodeError, ValueError) as error:
        return None, None, type(error).__name__


def verify_ocr_languages(executable, language):
    """Tesseract may silently continue with English if Chinese data is absent."""
    try:
        response = subprocess.run([str(executable), '--list-langs'], capture_output=True,
                                  timeout=15)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(f'OCR语言检查失败：{type(error).__name__}') from error
    if response.returncode:
        raise ValueError('OCR语言检查失败：Tesseract --list-langs返回错误')
    installed = set((response.stdout + response.stderr).decode('utf-8-sig', 'replace').splitlines())
    missing = set(language.split('+')) - installed
    if missing:
        raise ValueError('OCR缺少语言模型：' + ', '.join(sorted(missing)) +
                         '；请配置TESSDATA_PREFIX指向含相应.traineddata的目录')


def _ocr_rapid(image):
    """Local ONNX OCR; recognition is evidence text, never material verification."""
    global _RAPID_ENGINE
    try:
        from rapidocr import RapidOCR
        if _RAPID_ENGINE is None:
            _RAPID_ENGINE = RapidOCR()
        result = _RAPID_ENGINE(str(image))
        lines = list(result.txts or [])
        scores = [float(value) for value in (result.scores or [])]
        text = '\n'.join(lines).strip()
        quality = {'engine': 'rapidocr', 'confidence': round(100 * sum(scores) / len(scores), 2)
                   if scores else None, 'text_boxes': len(lines),
                   'low_confidence': not scores or min(scores) < 0.75,
                   'review_required': True}
        return text or None, None if text else 'empty_result', quality
    except Exception as error:
        return None, type(error).__name__, {'engine': 'rapidocr', 'review_required': True}


def _ocr(executable, image, language, engine='tesseract'):
    """Compare native and enhanced reads; retain disagreements for later checks."""
    if engine == 'rapidocr':
        text, error, quality = _ocr_rapid(image)
        if text or executable is None:
            return text, error, quality
        # Keep the existing Tesseract implementation as a local fallback.
        fallback_text, fallback_error, fallback_quality = _ocr(executable, image, language, 'tesseract')
        fallback_quality['rapidocr_error'] = error
        return fallback_text, fallback_error, fallback_quality
    from PIL import Image, ImageEnhance, ImageOps, ImageFilter

    image = Path(image)
    original, base_conf, base_error = _ocr_pass(executable, image, language, 3)
    variants = [{'name': 'original', 'confidence': base_conf,
                 'characters': len(original or ''), 'error': base_error}]
    enhanced, enhanced_conf, enhanced_error = None, None, None
    try:
        with Image.open(image) as source:
            if source.width * source.height > 50_000_000:
                raise ValueError('image_pixel_limit')
            prepared = ImageOps.exif_transpose(source).convert('RGB')
            if min(prepared.size) < 1200:
                ratio = min(2.0, 1200 / min(prepared.size))
                prepared = prepared.resize((int(prepared.width * ratio),
                                            int(prepared.height * ratio)), Image.Resampling.LANCZOS)
            prepared = ImageOps.autocontrast(ImageOps.grayscale(prepared), cutoff=1)
            prepared = ImageEnhance.Contrast(prepared).enhance(1.2)
            prepared = prepared.filter(ImageFilter.UnsharpMask(radius=1, percent=120, threshold=3))
            with tempfile.TemporaryDirectory() as directory:
                improved = Path(directory) / 'enhanced.png'
                prepared.save(improved)
                enhanced, enhanced_conf, enhanced_error = _ocr_pass(executable, improved,
                                                                    language, 11)
    except (OSError, ValueError) as error:
        enhanced_error = type(error).__name__
    variants.append({'name': 'enhanced_sparse', 'confidence': enhanced_conf,
                     'characters': len(enhanced or ''), 'error': enhanced_error})
    choices = [(name, value, conf) for name, value, conf in
               [('original', original, base_conf),
                ('enhanced_sparse', enhanced, enhanced_conf)] if value]
    if not choices:
        return None, base_error or enhanced_error or 'empty_result', {'variants': variants}
    # A short, high-confidence fragment must not replace a mostly readable page.
    substantial = [item for item in choices if len(item[1]) >= 0.6 * max(len(x[1]) for x in choices)]
    chosen = max(substantial, key=lambda item: ((item[2] or 0) +
                                               2 * math.log1p(len(item[1]))))
    disagreement = (round(SequenceMatcher(None, re.sub(r'\s+', '', original or ''),
                                           re.sub(r'\s+', '', enhanced or '')).ratio(), 3)
                    if original and enhanced else None)
    meta = {'engine': 'tesseract', 'selected_variant': chosen[0],
            'confidence': chosen[2], 'variants': variants,
            'variant_agreement': disagreement,
            'low_confidence': chosen[2] is None or chosen[2] < 75,
            'variant_disagreement': disagreement is not None and disagreement < 0.7,
            'alternate_text': (enhanced if chosen[0] == 'original' else original or '')[:6000]}
    return chosen[1], None, meta


def _ocr_selected(executable, image, language, engine):
    # Preserve the existing three-argument Tesseract seam used by G09 callers.
    return (_ocr(executable, image, language) if engine == 'tesseract' else
            _ocr(executable, image, language, engine))


def _ocr_chunk(record, location, text, kind, details=None):
    identity = {'record_id': record['id'], 'sha256': record['sha256'],
                'location': location, 'text': text, 'parser': PARSER_VERSION}
    return {'chunk_id': 'G09-CHUNK-' + digest(identity), 'document_id': record['id'],
            'revision': record['version'], 'location': location, 'kind': kind,
            'start': 0, 'end': len(text), 'text': text, 'text_sha256': digest(text),
            'details': {'method': 'ocr', 'review_required': True, **(details or {})},
            'previous_chunk_id': None, 'next_chunk_id': None}


def _image_refs(element):
    """Relationships for DrawingML and legacy VML images, in document order."""
    for node in element.iter():
        if node.tag.endswith('}blip'):
            identity = node.get(REL_NS + 'embed')
        elif node.tag.endswith('}imagedata'):
            identity = node.get(REL_NS + 'id')
        else:
            continue
        if identity:
            yield identity


def _docx_placements(document):
    """Locate visible body images using the same block numbering as A03."""
    for block_number, element in enumerate(document.element.body, 1):
        if element.tag == WORD_NS + 'p':
            for image_number, identity in enumerate(_image_refs(element), 1):
                yield f'Word正文块{block_number}图片{image_number}', identity
        elif element.tag == WORD_NS + 'tbl':
            row_number = 0
            for row in element.iterchildren():
                if row.tag != WORD_NS + 'tr':
                    continue
                row_number += 1
                column_number = 0
                for cell in row.iterchildren():
                    if cell.tag != WORD_NS + 'tc':
                        continue
                    column_number += 1
                    for image_number, identity in enumerate(_image_refs(cell), 1):
                        location = (f'Word表格块{block_number}第{row_number}行'
                                    f'第{column_number}列图片{image_number}')
                        yield location, identity


def _key_image_plan(placements, chunks, requirements, budget):
    from local_tool_direct_evidence_01 import families, route

    patterns = {
        'registration': r'营业执照|组织登记证',
        'admission': r'准入|备案截图',
        'credit': r'失信|信用查询|信誉证明',
        'finance': r'审计报告|财务报表|纳税|完税|资产负债表',
        'performance': r'合同|业绩证明|验收证明',
        'personnel': r'毕业证|学历证明|职称证|社保证明|劳动合同|注册证',
    }
    requested = set().union(*(families(row) for row in requirements
                              if route(row) == 'document_review'))
    labels = {}
    for chunk in chunks:
        block, row, _, _ = _word_position(chunk)
        body = chunk['text'].strip()
        if len(body) > 160 or body.startswith(('注：', '注:', '须提供', '应提供')):
            continue
        categories = {key for key, pattern in patterns.items() if re.search(pattern, body)}
        if categories:
            labels.setdefault((block, row), set()).update(categories)

    groups = {}
    for location, relationship in placements:
        block, row, _, _ = _word_position({'location': location, 'kind': ''})
        key = next((position for position in [(block, row), (block, 0)] +
                    [(block - offset, 0) for offset in range(1, 4)]
                    if position in labels), None)
        categories = labels.get(key, set())
        if categories and not categories & requested:
            continue
        groups.setdefault(key if key is not None else ('unknown', 0), []).append(
            (location, relationship))

    queues = []
    for key, images in groups.items():
        if key[0] == 'unknown':
            continue
        categories = labels[key]
        limit = 4 if categories & {'performance', 'credit', 'finance'} else 2
        ordered = images[:1] + images[-1:] + images[1:-1]
        queues.append(list(dict.fromkeys(ordered))[:limit])
    unknown = groups.get(('unknown', 0), [])
    if unknown and requested:
        queues.append(list(dict.fromkeys(unknown[:2] + unknown[-2:])))
    selected = set()
    selected_relationships = set()
    for rank in range(max(map(len, queues), default=0)):
        for queue in queues:
            if rank < len(queue):
                location, relationship = queue[rank]
                if relationship in selected_relationships or len(selected_relationships) < budget:
                    selected_relationships.add(relationship)
                    selected.add(location)
    return selected


def _ocr_docx_images(record, executable, language, progress=None, *, chunks_for_plan=None,
                     requirements=None, image_budget=40, ocr_engine='tesseract'):
    from docx import Document

    path = Path(record['file_path'])
    document = Document(path)
    with zipfile.ZipFile(path) as archive:
        media = {item.filename for item in archive.infolist()
                 if item.filename.startswith('word/media/') and not item.is_dir()}
    chunks, gaps, used_media, cache = [], [], set(), {}
    image_locations = list(_docx_placements(document))
    selected = (_key_image_plan(image_locations, chunks_for_plan, requirements, image_budget)
                if requirements is not None else None)
    skipped = []
    placements = 0
    for location, relationship_id in image_locations:
        placements += 1
        if progress and (placements == 1 or placements % 10 == 0 or
                         placements == len(image_locations)):
            progress(placements, len(image_locations))
        part = document.part.related_parts.get(relationship_id)
        if part is None or not part.content_type.startswith('image/'):
            gaps.append({'location': location, 'reason': '图片关系未解析',
                         'relationship_id': relationship_id})
            continue
        media_path = str(part.partname).lstrip('/')
        used_media.add(media_path)
        if selected is not None and location not in selected:
            skipped.append(location)
            continue
        try:
            blob = part.blob
        except Exception as error:
            gaps.append({'location': location, 'reason': 'DOCX图片读取失败',
                         'error_code': type(error).__name__, 'media_path': media_path})
            continue
        image_sha256 = hashlib.sha256(blob).hexdigest()
        details = {'relationship_id': relationship_id, 'media_path': media_path,
                   'image_sha256': image_sha256, 'image_bytes': len(blob),
                   'content_type': part.content_type, 'placement': location}
        if len(blob) > 40 * 1024 * 1024:
            gaps.append({'location': location, 'reason': '单张图片超过OCR大小上限',
                         **details})
            continue
        if image_sha256 not in cache:
            suffix = Path(media_path).suffix or '.img'
            with tempfile.TemporaryDirectory() as directory:
                image = Path(directory) / ('embedded' + suffix)
                image.write_bytes(blob)
                cache[image_sha256] = _ocr_selected(executable, image, language, ocr_engine)
        text, error, quality = cache[image_sha256]
        if text:
            chunks.append(_ocr_chunk(record, location, text, 'ocr_docx_image',
                                     {**details, 'ocr_quality': quality}))
        else:
            gaps.append({'location': location, 'reason': 'DOCX图片OCR未取得文字',
                         'error_code': error or 'empty_result', **details})
    remaining = media - used_media
    if remaining:
        gaps.append({'location': 'Word非正文图片', 'reason': '图片不在已定位的正文或表格中',
                     'image_count': len(remaining)})
    if skipped:
        gaps.append({'location': 'DOCX嵌入图片', 'reason': '按条件及预算跳过部分图片',
                     'skipped_locations': skipped})
    return chunks, gaps, {'images_in_package': len(media), 'body_image_placements': placements,
                           'ocr_text_placements': len(chunks),
                           'ocr_unique_attempts': len(cache),
                           'skipped_placements': len(skipped),
                           'unlocated_images': len(remaining)}


def _word_position(chunk):
    match = re.match(r'^Word(?:正文|表格)块(\d+)(?:第(\d+)行)?', chunk['location'])
    if not match:
        return (10**9, 0, 0, 0)
    block, row = int(match.group(1)), int(match.group(2) or 0)
    return (block, row, chunk['kind'] == 'ocr_docx_image', chunk.get('start', 0))


def _relink(chunks):
    chunks.sort(key=_word_position)
    for index, chunk in enumerate(chunks):
        chunk['previous_chunk_id'] = chunks[index-1]['chunk_id'] if index else None
        chunk['next_chunk_id'] = chunks[index+1]['chunk_id'] if index + 1 < len(chunks) else None


def _ocr_image(record, executable, language, ocr_engine='tesseract'):
    location = '图片全幅'
    text, error, quality = _ocr_selected(executable, Path(record['file_path']), language, ocr_engine)
    chunks = [_ocr_chunk(record, location, text, 'ocr_image',
                         {'ocr_quality': quality})] if text else []
    gaps = [] if text else [{'location': location, 'reason': 'OCR未取得文字',
                             'error_code': error or 'empty_result'}]
    return chunks, gaps


def _image_review(text, image, expected_subject=None):
    """Deterministic search hints. None of these signals verifies a material."""
    from PIL import Image
    compact = re.sub(r'\s+', '', text or '')
    kinds = (('enterprise_registry_screen', '国家企业信用信息公示系统'),
             ('enforcement_search_screen', '中国执行信息公开网'),
             ('credit_china_screen', '信用中国'),
             ('procurement_credit_screen', '中国政府采购网'),
             ('judgment_search_screen', '中国裁判文书网'),
             ('admission_certificate', '分包商资格准入证书'),
             ('business_license', '营业执照'))
    kind = ('business_license' if '营业执照' in compact and
            '国家市场监督管理总局监制' in compact else
            next((name for name, marker in kinds if marker in compact), 'unclassified_image'))
    try:
        with Image.open(image) as source:
            width, height = source.size
    except OSError:
        width, height = 0, 0
    flags = ['image_ocr_requires_manual_review']
    if min(width, height) < 900:
        flags.append('small_image_fields_not_safe_to_autofill')
    identity_match = None
    if expected_subject:
        identity_match = re.sub(r'\s+', '', expected_subject) in compact
        if not identity_match:
            flags.append('expected_subject_not_exactly_found_in_ocr')
    dates = sorted(set(re.findall(r'20\d{2}[-/.年]\d{1,2}[-/.月]\d{1,2}日?', text or '')))
    if dates:
        flags.append('date_roles_not_verified')
    if kind.endswith('_screen'):
        flags.append('query_subject_scope_date_and_result_not_verified')
    return {'kind_hint': kind, 'pixel_size': [width, height],
            'expected_subject_exact_match': identity_match,
            'date_candidates_unclassified': dates, 'review_flags': flags,
            'automatic_eligibility_decided': False}


def _ocr_pdf_missing(record, chunks, executable, language, ocr_engine='tesseract'):
    import pypdfium2 as pdfium
    path = Path(record['file_path'])
    existing = {item['location'] for item in chunks if item['text'].strip()}
    added, issues = [], []
    with pdfium.PdfDocument(str(path)) as document:
        missing = [page for page in range(1, len(document) + 1)
                   if f'PDF第{page}页' not in existing]
        for page in missing:
            location = f'PDF第{page}页'
            try:
                with tempfile.TemporaryDirectory() as directory:
                    image = Path(directory) / 'page.png'
                    document[page - 1].render(scale=1.5).to_pil().save(image)
                    text, error, quality = _ocr_selected(executable, image, language, ocr_engine)
                if text:
                    added.append(_ocr_chunk(record, location, text, 'ocr_page',
                                            {'ocr_quality': quality}))
                else:
                    issues.append({'location': location, 'reason': 'OCR未取得文字',
                                   'error_code': error or 'empty_result'})
            except Exception as error:
                issues.append({'location': location, 'reason': 'OCR页面渲染失败',
                               'error_code': type(error).__name__})
    return added, issues


def _select(manifest, record_ids):
    records = manifest['records']
    index = {row['id']: row for row in records}
    if record_ids:
        if len(record_ids) != len(set(record_ids)) or set(record_ids) - set(index):
            raise ValueError('选择的材料记录ID不存在或重复')
        return [index[identity] for identity in record_ids]
    latest = {}
    for row in records:
        old = latest.get(row['material_id'])
        if old is None or row['version'] > old['version']:
            latest[row['material_id']] = row
    return list(latest.values())


def build(manifest, record_ids=None, ocr_exe=None, ocr_language='chi_sim+eng',
          progress=None, *, ocr_requirements=None, image_budget=40,
          ocr_engine='tesseract', expected_subject=None):
    if type(image_budget) is not int or image_budget < 1:
        raise ValueError('图片 OCR 预算须为正整数')
    validate_manifest(manifest)
    records = _select(manifest, record_ids)
    if not records:
        raise ValueError('G08清单没有可解析的材料')
    if not isinstance(ocr_language, str) or not ocr_language or not re.fullmatch(r'[A-Za-z0-9_+]+', ocr_language):
        raise ValueError('OCR语言参数无效')
    if ocr_engine not in ('rapidocr', 'tesseract'):
        raise ValueError('OCR引擎须为rapidocr或tesseract')
    if ocr_engine == 'rapidocr':
        try:
            import rapidocr  # noqa: F401
        except ImportError as error:
            raise ValueError('缺少本地rapidocr依赖') from error
    executable = None
    if ocr_exe is not None:
        executable = Path(ocr_exe).resolve(strict=True)
        if not executable.is_file():
            raise ValueError('OCR程序路径不是文件')
        verify_ocr_languages(executable, ocr_language)
    ocr_enabled = ocr_engine == 'rapidocr' or executable is not None
    documents = []
    for record in records:
        path = Path(record['file_path'])
        if not path.is_file() or path.stat().st_size != record['bytes'] or file_hash(path) != record['sha256']:
            raise ValueError(f"材料{record['id']}缺失或内容已变化；请先建立G08新版本")
        if record['format'] == 'image':
            chunks, gaps = _ocr_image(record, executable, ocr_language, ocr_engine) if ocr_enabled else (
                [], [{'location': '图片全幅', 'reason': '需要OCR；当前未配置OCR程序'}])
            coverage = {'status': 'partial' if chunks else 'blocked', 'unparsed': gaps,
                        'ocr_used': ocr_enabled, 'characters': sum(len(c['text']) for c in chunks),
                        'image_review': _image_review('\n'.join(c['text'] for c in chunks), path,
                                                      expected_subject)}
        else:
            parsed = parse_file(path, path.suffix.lower(), record['id'],
                                record['version'], record['sha256'])
            chunks = parsed['chunks']
            source_coverage = parsed['coverage']
            gaps = deepcopy(source_coverage['unparsed'])
            image_ocr = None
            if record['format'] == 'pdf' and ocr_enabled:
                ocr_attempted = False
                try:
                    added, ocr_gaps = _ocr_pdf_missing(record, chunks,
                                                       executable, ocr_language, ocr_engine)
                    ocr_attempted = bool(added or ocr_gaps)
                    chunks.extend(added)
                    recovered = {chunk['location'] for chunk in added}
                    gaps = [gap for gap in gaps if gap['location'] not in recovered]
                    gaps.extend(ocr_gaps)
                except Exception as error:
                    ocr_attempted = True
                    gaps.append({'location': 'PDF未提取文字的页面',
                                 'reason': 'OCR未能运行', 'error_code': type(error).__name__})
            elif record['format'] == 'docx' and ocr_enabled:
                ocr_attempted = True
                try:
                    added, ocr_gaps, image_ocr = _ocr_docx_images(record, executable,
                        ocr_language, progress, chunks_for_plan=chunks,
                        requirements=ocr_requirements, image_budget=image_budget,
                        ocr_engine=ocr_engine)
                    chunks.extend(added)
                    _relink(chunks)
                    gaps = [gap for gap in gaps if gap['location'] != '嵌入图片']
                    gaps.extend(ocr_gaps)
                except Exception as error:
                    gaps.append({'location': 'DOCX嵌入图片', 'reason': 'OCR未能完成',
                                 'error_code': type(error).__name__})
            else:
                ocr_attempted = False
            coverage = {'status': 'blocked' if not chunks else 'partial' if gaps else 'text_extracted',
                        'unparsed': gaps, 'ocr_used': ocr_attempted,
                        'characters': sum(len(c['text']) for c in chunks),
                        'upstream_parser_version': source_coverage['parser_version']}
            if image_ocr is not None:
                coverage['image_ocr'] = image_ocr
        documents.append({'record_id': record['id'], 'material_id': record['material_id'],
                          'version': record['version'], 'sha256': record['sha256'],
                          'format': record['format'], 'purpose': record['purpose'],
                          'subject': record['subject'], 'section_ids': record['section_ids'],
                          'chunks': chunks, 'coverage': coverage})
    return {'schema_version': 1, 'stage': 'G09', 'parser_version': PARSER_VERSION,
            'project_id': manifest['project_id'], 'section_id': manifest['section_id'],
            'round_id': manifest['round_id'], 'g08_sha256': digest(manifest),
            'selected_record_ids': [row['id'] for row in records],
            'documents': documents,
            'summary': {'documents': len(documents),
                        'chunks': sum(len(d['chunks']) for d in documents),
                        'coverage_gaps': sum(len(d['coverage']['unparsed']) for d in documents),
                        'blocked_documents': sum(d['coverage']['status'] == 'blocked' for d in documents)},
            'note': '文字和OCR均为待核材料；未解析范围不能视为无内容，尚未提取或确认企业事实。'}


def verify(result, manifest):
    validate_manifest(manifest)
    if result.get('stage') != 'G09' or result.get('g08_sha256') != digest(manifest):
        raise ValueError('G09与当前G08快照不匹配')
    index = {row['id']: row for row in manifest['records']}
    if len(result.get('documents', [])) != len(result.get('selected_record_ids', [])):
        raise ValueError('G09材料集合不完整')
    if [row['record_id'] for row in result['documents']] != result['selected_record_ids'] or len(
            set(result['selected_record_ids'])) != len(result['selected_record_ids']):
        raise ValueError('G09材料引用重复或顺序不一致')
    for document in result['documents']:
        record = index.get(document['record_id'])
        if record is None or document['sha256'] != record['sha256']:
            raise ValueError('G09材料版本来源不匹配')
        path = Path(record['file_path'])
        if not path.is_file() or file_hash(path) != record['sha256']:
            raise ValueError('G09原始材料已变化')
        for chunk in document['chunks']:
            if chunk['document_id'] != record['id'] or chunk['text_sha256'] != digest(chunk['text']):
                raise ValueError('G09片段来源或内容指纹无效')
    summary = result['summary']
    if summary['documents'] != len(result['documents']) or summary['chunks'] != sum(
            len(d['chunks']) for d in result['documents']) or summary['coverage_gaps'] != sum(
            len(d['coverage']['unparsed']) for d in result['documents']):
        raise ValueError('G09摘要与明细不一致')
    return result['summary']
