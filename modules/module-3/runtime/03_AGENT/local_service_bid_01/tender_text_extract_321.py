"""3.2.1 文本招标文件全文候选提取；结果必须人工核对。"""
import argparse
import csv
import hashlib
import json
import re
import sys
from difflib import SequenceMatcher
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCUMENT = HERE.parent / 'local_service_document_01'
sys.path.insert(0, str(DOCUMENT))
sys.path.insert(0, str(HERE))
from local_tool_model_connect_01 import load_config, request_json, ModelRequestError
from local_tool_bid_extract_01 import SYSTEM as A04_SYSTEM, PROMPT_VERSION as A04_PROMPT_VERSION

KINDS = {'qualification', 'scoring', 'rejection'}
DEFAULT_CONFIG = DOCUMENT / 'local_data_config_01' / 'local_model_connection_01.json'
EXTRA = '''你正在处理文本招标文件的单个连续片段。相邻上下文用于识别跨页续文、前提和后果；quote必须逐字来自当前片段，不可引用上下文。
返回JSON对象：{"candidates":[{"category":"qualification|scoring|rejection","text":"完整条件及后果","quote":"当前片段中的连续原文短引文"}]}。
没有三类内容时返回{"candidates":[]}。每片段最多8项。不得输出评分预测、投标人是否合格或投标书内容。
前附表和本项目专用条款优先。project_rules中明确写为无的保证金条件不适用；评标方法为综合评分法时，最低评标价法专属规则不适用。若本项目明确不接受联合体、非专门面向中小企业，通用须知中的条件式联合体或专门面向中小企业规则不是本项目的现行资格/否决条款。
仅将投标人投标无效、被否决、不予受理等后果列为rejection；项目废标、单项不得分、投标文件以外资料拒收、合同授予程序不可列为rejection。
scoring须是具体得分条件、价格扣除、评分计算或候选人排序规则；不要把合同授予标准、独立的声明函格式列为评分项。价格扣除须保留适用主体、扣除比例及证明条件。
资格审查“任一项不符合则不合格”是总后果，不是独立资格条件。原文处于投标人填写示例、承诺函或历史文件引用时，不自动当作本次招标规则。
评分表的组上限与子项得分须分别识别；一个证明材料要求必须并入它所支持的评分项，不能独立成为评分项。
若采购对象为研究或服务，通用须知中的“同品牌产品”“节能产品”规则须先判断本项目是否涉及该类产品；没有明确适用依据则不要作为本项目评分项。
只输出本项目实际适用的候选，不要为了凑数量提取通用条件式示例。'''


def normalized(value):
    return re.sub(r'\s+', '', value)


def file_hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def chunks_from_pdf(path, max_chars):
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        raise ValueError('PDF已加密，请提供可读取文本副本')
    if not 1 <= len(reader.pages) <= 400:
        raise ValueError('PDF页数须在1—400之间')
    chunks, pages, page_texts = [], [], {}
    for page_no, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ''
        page_texts[page_no] = text
        if not text.strip():
            pages.append({'page': page_no, 'status': 'no_extractable_text', 'characters': 0})
            continue
        if len(text.strip()) <= 40 and not re.search(r'[^\W\d_]', text):
            pages.append({'page': page_no, 'status': 'no_substantive_text', 'characters': len(text)})
            continue
        pages.append({'page': page_no, 'status': 'text_extracted', 'characters': len(text)})
        lines = text.splitlines(keepends=True)
        current, start = '', 0
        def emit(part, offset):
            if part.strip():
                chunk_id = hashlib.sha256(f'{page_no}|{offset}|{part}'.encode('utf-8')).hexdigest()[:20]
                chunks.append({'id': 'TXT-' + chunk_id, 'page': page_no,
                               'start': offset, 'text': part})
        for line in lines:
            if len(line) > max_chars:
                if current:
                    emit(current, start); start += len(current); current = ''
                for pos in range(0, len(line), max_chars):
                    emit(line[pos:pos + max_chars], start + pos)
                start += len(line)
            elif current and len(current) + len(line) > max_chars:
                emit(current, start); start += len(current); current = line
            else:
                current += line
        emit(current, start)
    return pages, chunks, page_texts


def project_rules(page_texts):
    """Only explicit project-specific negatives; uncertain cases remain for review."""
    rules = {'joint_bid_allowed': None, 'sme_only': None, 'import_allowed': None,
             'bid_bond_required': None, 'evaluation_method': None,
             'source_pages': {}}
    for page, text in page_texts.items():
        compact = normalized(text)
        checks = {
            'joint_bid_allowed': (r'(?:本项目|是否允许|是否接受).{0,18}(?:联合体).{0,12}(?:不接受|不允许|否)',
                                  r'本项目不接受联合体'),
            'sme_only': (r'是否专门面向中小企业.{0,12}(?:否|不)',
                         r'本项目不专门面向中小企业'),
            'import_allowed': (r'是否允许采购进口产品.{0,12}(?:否|不)',
                               r'本项目不接受进口产品')}
        for key, patterns in checks.items():
            if rules[key] is None and any(re.search(pattern, compact) for pattern in patterns):
                rules[key] = False
                rules['source_pages'][key] = page
        # Project-specific front matter takes precedence over generic bidder instructions.
        if page <= 15 and rules['bid_bond_required'] is None and re.search(r'投标保证金[:：]?无(?:\b|\d|投标有效期|$)', compact):
            rules['bid_bond_required'] = False
            rules['source_pages']['bid_bond_required'] = page
        if page <= 15 and rules['evaluation_method'] is None and re.search(r'本项目采用综合评分法|采用综合评分法确定中标候选人', compact):
            rules['evaluation_method'] = '综合评分法'
            rules['source_pages']['evaluation_method'] = page
        if page <= 15 and rules['evaluation_method'] is None and re.search(r'本项目采用最低评标价法|采用最低评标价法确定中标候选人', compact):
            rules['evaluation_method'] = '最低评标价法'
            rules['source_pages']['evaluation_method'] = page
    return rules


def load_checkpoint(path, source_hash, prompt_version, model, max_chars):
    if not path.exists():
        return {'source_sha256': source_hash, 'prompt_version': prompt_version,
                'model': model, 'max_chars': max_chars, 'results': {}}
    data = json.loads(path.read_text(encoding='utf-8'))
    for key, expected in (('source_sha256', source_hash), ('prompt_version', prompt_version),
                          ('model', model), ('max_chars', max_chars)):
        if data.get(key) != expected:
            raise ValueError(f'续跑记录的{key}与当前输入不同，请换输出目录')
    return data


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def extract_chunk(chunk, config, page_texts, rules):
    page = chunk['page']
    current = page_texts[page]
    previous = (page_texts.get(page - 1, '')[-350:] if chunk['start'] == 0
                else current[max(0, chunk['start'] - 350):chunk['start']])
    following = (page_texts.get(page + 1, '')[:350]
                 if chunk['start'] + len(chunk['text']) >= len(current)
                 else current[chunk['start'] + len(chunk['text']):chunk['start'] + len(chunk['text']) + 350])

    def invoke(part):
        content = {'page': page, 'text': part, 'preceding_context': previous,
                   'following_context': following, 'project_rules': rules,
                   'task': '仅提取qualification、scoring、rejection三类候选'}
        result = request_json(config, A04_SYSTEM + '\n' + EXTRA,
                              json.dumps(content, ensure_ascii=False))
        rows = result.get('candidates')
        if not isinstance(rows, list):
            raise ValueError('模型candidates不是数组')
        if len(rows) > 8:
            raise ValueError(f'单次返回{len(rows)}条，超过8条上限')
        clean = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != {'category', 'text', 'quote'}:
                raise ValueError('候选字段无效')
            if row['category'] not in KINDS or not all(isinstance(row[k], str) and row[k].strip()
                                                        for k in ('text', 'quote')):
                raise ValueError('候选类别、正文或引文无效')
            if normalized(row['quote']) not in normalized(part):
                raise ValueError('候选引文不能定位到当前片段')
            clean.append({'category': row['category'], 'text': row['text'],
                          'quote': row['quote'], 'page': page,
                          'chunk_id': chunk['id'], 'source_start': chunk['start'],
                          'context_pages': [p for p in (page - 1, page + 1) if p in page_texts],
                          'review_status': 'pending'})
        return clean, getattr(result, 'usage', {})

    def extract_or_split(part, depth=0):
        initial_usage = {}
        try:
            rows, usage = invoke(part)
            if len(rows) < 8 or depth >= 3 or len(part) < 450:
                return rows, usage, len(rows) == 8
            initial_usage = usage
            # Exactly eight may mean the model truncated a dense scoring table.
            # Re-read smaller pieces instead of treating the cap as complete.
        except ModelRequestError as error:
            if error.code != 'response_incomplete' or depth >= 3 or len(part) < 300:
                raise
        except ValueError:
            if depth >= 3 or len(part) < 300:
                raise
        midpoint = len(part) // 2
        boundary = part.find('\n', midpoint)
        if boundary < 0 or boundary > len(part) * 0.8:
            boundary = midpoint
        first, usage1, capped1 = extract_or_split(part[:boundary], depth + 1)
        second, usage2, capped2 = extract_or_split(part[boundary:], depth + 1)
        usage = {k: initial_usage.get(k, 0) + usage1.get(k, 0) + usage2.get(k, 0)
                 for k in set(initial_usage) | set(usage1) | set(usage2)}
        return first + second, usage, capped1 or capped2

    return extract_or_split(chunk['text'])


def review_flags(item, rules):
    text = item['text']
    flags = []
    if rules['joint_bid_allowed'] is False and '联合体' in text and not re.search(r'不接受|不允许|不得联合体', text):
        flags.append('项目不接受联合体：核对通用条款是否不适用')
    if rules['sme_only'] is False and '专门面向中小企业' in text and re.search(r'若|如|如果', text):
        flags.append('项目非专门面向中小企业：核对条件式条款')
    if item['category'] == 'qualification' and re.search(r'有一项不符合|任一项不符合', text):
        flags.append('资格审查总后果，非独立资格条件')
    if item['category'] == 'rejection' and re.search(r'项目废标|采购项目废标', text):
        flags.append('项目废标不等于投标人被否决')
    if item['category'] == 'rejection' and re.search(r'文件以外.{0,12}拒收|资料.{0,8}拒收', text):
        flags.append('拒收补充资料不等于投标无效')
    if item['category'] == 'scoring' and re.search(r'合同授予|授予合同', text):
        flags.append('合同授予程序不是独立评分项')
    if item['category'] == 'scoring' and re.search(r'声明函|证明文件', text) and not re.search(r'分|扣除|评审', text):
        flags.append('仅证明材料要求，须关联具体评分规则')
    if rules['bid_bond_required'] is False and '投标保证金' in text:
        flags.append(f"不适用：本项目投标保证金为无（PDF第{rules['source_pages']['bid_bond_required']}页）")
    if rules['evaluation_method'] == '综合评分法' and '最低评标价法' in text:
        flags.append(f"不适用：本项目采用综合评分法（PDF第{rules['source_pages']['evaluation_method']}页）")
    if rules['evaluation_method'] == '最低评标价法' and '综合评分法' in text:
        flags.append(f"不适用：本项目采用最低评标价法（PDF第{rules['source_pages']['evaluation_method']}页）")
    if item['category'] == 'scoring' and re.search(r'节能产品政府采购清单|同品牌产品', text):
        flags.append('产品相关通用规则：核对本项目采购对象及专用条款')
    if item['category'] == 'scoring' and re.search(r'仅.{0,10}提供.{0,30}复印件|未按要求提供证明材料', text) and not re.search(r'\d+分|评分|得分|对应业绩', text):
        flags.append('证明材料应并入对应评分项，不应单列')
    return flags


def duplicate_candidate(a, b):
    if a['category'] != b['category']:
        return False
    left, right = normalized(a['text']), normalized(b['text'])
    # Similar wording for distinct ISO certificates or personnel certificates is not a duplicate.
    for label in ('ISO9001', 'ISO14001', 'ISO45001', '物联网工程师', '数据治理工程师', '通信专业技术人员'):
        if (label in left) != (label in right):
            return False
    return SequenceMatcher(None, left, right).ratio() >= 0.88


def report(pdf, pages, chunks, checkpoint, out, rules, max_pages):
    rows, failed, capped = [], [], []
    for chunk in chunks:
        record = checkpoint['results'].get(chunk['id'])
        if record is None:
            continue
        if record['status'] == 'failed':
            failed.append({'chunk_id': chunk['id'], 'page': chunk['page'],
                           'error_code': record['error_code'],
                           'error_detail': record.get('error_detail', '')})
        else:
            rows.extend(record['candidates'])
            if record.get('candidate_cap_unresolved', False):
                capped.append({'chunk_id': chunk['id'], 'page': chunk['page']})
    groups = {}
    for row in rows:
        # Group repetitions only; retain every occurrence and never auto-merge conflicting rules.
        key = (row['category'], normalized(row['text']))
        groups.setdefault(key, []).append(row)
    items = []
    for members in groups.values():
        first = members[0]
        items.append({'category': first['category'], 'text': first['text'],
                      'sources': [{'page': r['page'], 'chunk_id': r['chunk_id'],
                                   'source_start': r['source_start'], 'quote': r['quote']}
                                  for r in members],
                      'review_status': 'pending', 'review_decision': '',
                      'review_note': ''})
    items.sort(key=lambda row: (row['sources'][0]['page'], row['category'], row['text']))
    for index, item in enumerate(items):
        item['review_flags'] = review_flags(item, rules)
        for previous in items[:index]:
            if duplicate_candidate(previous, item):
                item['review_flags'].append('疑似重复条款：人工核对全部来源和适用条件')
                break
        item['applicability'] = ('not_applicable' if any(flag.startswith('不适用：') for flag in item['review_flags'])
                                 else 'needs_review')
    done = [key for key, value in checkpoint['results'].items() if value['status'] == 'processed']
    missing = [c for c in chunks if c['id'] not in checkpoint['results']]
    output = {'schema_version': 1, 'stage': '3.2.1', 'source_file': str(pdf),
              'scope': f'first_{max_pages}_pdf_pages' if max_pages else 'all_pdf_pages',
              'source_sha256': checkpoint['source_sha256'],
              'prompt_version': checkpoint['prompt_version'], 'model': checkpoint['model'],
              'project_rules': rules,
              'generated_at': datetime.now(timezone.utc).isoformat(),
              'coverage': {'pages_total': len(pages), 'pages_without_text': [p['page'] for p in pages if p['status'] == 'no_extractable_text'],
                           'pages_skipped_non_substantive': [p['page'] for p in pages if p['status'] == 'no_substantive_text'],
                           'chunks_total': len(chunks), 'chunks_processed': len(done),
                           'chunks_failed': failed,
                           'candidate_cap_review_required': capped,
                           'chunks_unprocessed': [{'chunk_id': c['id'], 'page': c['page']} for c in missing],
                           'semantic_completeness_verified': False,
                           'full_text_processing_completed': len(done) == len(chunks) and not failed and not missing and all(p['status'] != 'no_extractable_text' for p in pages)},
              'candidates': items,
              'note': '原文定位和全文处理均不证明语义提取完整；适用性需人工核准，尤其是评分组上限。'}
    save(out / '3.2.1-候选与覆盖报告.json', output)
    with (out / '3.2.1-人工校核清单.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['序号', '类别', 'PDF页码', '提取条款', '原文引文', '原文片段ID', '适用性', '核对提示',
                         '人工结论(正确/修改/删除/漏项)', '修改或补充内容', '核对人'])
        for index, item in enumerate(items, 1):
            writer.writerow([index, item['category'], ','.join(str(s['page']) for s in item['sources']),
                             item['text'], ' | '.join(s['quote'] for s in item['sources']),
                             ','.join(s['chunk_id'] for s in item['sources']),
                             item['applicability'], '；'.join(item['review_flags']), '', '', ''])
        for page in pages:
            writer.writerow(['', '页级漏项核对', page['page'],
                             f"该页提取候选{sum(any(s['page'] == page['page'] for s in i['sources']) for i in items)}条；请对照PDF查漏",
                             '', '', '', '', '待核对', '', ''])
        for page in output['coverage']['pages_without_text']:
            writer.writerow(['', '未解析页', page, '', '', '', '', '', '待核对', '', ''])
        for row in failed:
            writer.writerow(['', '提取失败', row['page'], '', '', row['chunk_id'], '', '', '待重试',
                             '；'.join(filter(None, (row['error_code'], row['error_detail']))), ''])
        for row in output['coverage']['chunks_unprocessed']:
            writer.writerow(['', '未处理', row['page'], '', '', row['chunk_id'], '', '', '待处理', '', ''])
        for row in capped:
            writer.writerow(['', '候选上限', row['page'], '', '', row['chunk_id'], '', '', '待核对', '该片段返回至少8条，可能仍有漏项', ''])
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument('--max-chars', type=int, default=900)
    parser.add_argument('--max-calls', type=int, default=0,
                        help='本次最多调用数；0为处理全部。可在同一输出目录续跑')
    parser.add_argument('--max-pages', type=int, default=0,
                        help='仅处理PDF前N页；0为全部页。与max-calls不同')
    parser.add_argument('--plan-only', action='store_true', help='仅生成覆盖计划，不调用AI')
    parser.add_argument('--retry-failed', action='store_true', help='续跑时重新调用失败片段')
    parser.add_argument('--full-analysis', action='store_true', help='按18项任务生成带原文引文的招标分析档案')
    parser.add_argument('--analysis-max-calls', type=int, default=30, help='18项分析本次调用上限；默认30，可续跑；0为全部')
    args = parser.parse_args()
    if not 300 <= args.max_chars <= 1800 or args.max_calls < 0 or args.max_pages < 0 or args.analysis_max_calls < 0:
        raise ValueError('max-chars须在300—1800，max-calls/max-pages不得为负')
    if args.full_analysis and args.plan_only:
        raise ValueError('18项招标分析需要模型调用，不能与plan-only同时使用')
    pdf = args.pdf.resolve(strict=True)
    if pdf.suffix.lower() != '.pdf': raise ValueError('当前仅支持文本PDF')
    args.out.mkdir(parents=True, exist_ok=True)
    pages, chunks, page_texts = chunks_from_pdf(pdf, args.max_chars)
    rules = project_rules(page_texts)
    if args.max_pages:
        pages = [page for page in pages if page['page'] <= args.max_pages]
        chunks = [chunk for chunk in chunks if chunk['page'] <= args.max_pages]
    config = None if args.plan_only else load_config(args.config)
    checkpoint_file = args.out / '3.2.1-断点记录.json'
    checkpoint = load_checkpoint(checkpoint_file, file_hash(pdf), A04_PROMPT_VERSION + f'+321-text-5-pages-{args.max_pages}',
                                 'plan-only' if args.plan_only else config['model'], args.max_chars)
    calls = 0
    for chunk in chunks:
        if args.plan_only: continue
        old = checkpoint['results'].get(chunk['id'])
        if old and (old['status'] == 'processed' or not args.retry_failed): continue
        if args.max_calls and calls >= args.max_calls: break
        try:
            candidates, usage, cap_unresolved = extract_chunk(chunk, config, page_texts, rules)
            checkpoint['results'][chunk['id']] = {'status': 'processed',
                                                 'candidates': candidates, 'usage': usage,
                                                 'candidate_cap_unresolved': cap_unresolved}
        except ModelRequestError as error:
            checkpoint['results'][chunk['id']] = {'status': 'failed', 'error_code': error.code}
        except ValueError as error:
            checkpoint['results'][chunk['id']] = {'status': 'failed',
                                                 'error_code': 'invalid_model_output',
                                                 'error_detail': str(error)[:200]}
        save(checkpoint_file, checkpoint)
        calls += 1
        print(f"PDF第{chunk['page']}页 {chunk['id']} {checkpoint['results'][chunk['id']]['status']}", flush=True)
    result = report(pdf, pages, chunks, checkpoint, args.out, rules, args.max_pages)
    if args.full_analysis:
        from local_tool_bid_analysis_tasks_01 import analyze
        extended = analyze({page: value for page, value in page_texts.items()
                            if not args.max_pages or page <= args.max_pages},
                           config, args.out, checkpoint['source_sha256'],
                           max_calls=args.analysis_max_calls, retry_failed=args.retry_failed)
        result['full_analysis_file'] = '3.2.1-18项招标分析.json'
        result['full_analysis_completed'] = extended['full_text_processing_completed']
        save(args.out / '3.2.1-候选与覆盖报告.json', result)
    print(json.dumps({'output': str(args.out), 'pages': len(pages), 'chunks': len(chunks),
                      'processed': result['coverage']['chunks_processed'],
                      'failed': len(result['coverage']['chunks_failed']),
                      'unprocessed': len(result['coverage']['chunks_unprocessed']),
                      'candidates': len(result['candidates']),
                      'full_text_processing_completed': result['coverage']['full_text_processing_completed']}, ensure_ascii=False))


if __name__ == '__main__': main()
