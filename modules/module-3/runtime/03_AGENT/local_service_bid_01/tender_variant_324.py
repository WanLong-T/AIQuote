"""3.2.4 first version: derive three reviewable bids from a 3.2.2 package.

The baseline is never edited. This tool does not call AI or invent prices.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

from docx import Document


ROLES = ('standard', 'concise', 'competitive')
PENDING = '待本次报价确认'


def read_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def chars(doc: Document) -> int:
    return sum(len(re.sub(r'\s+', '', p.text)) for p in doc.paragraphs)


def compact(text: str) -> str:
    """Extract original sentences; keep requirements, figures and conclusions."""
    parts = re.split(r'(?<=[。！？；;])', text)
    parts = [part for part in parts if part.strip()]
    if len(text) < 220 or len(parts) < 4:
        return text
    keep = {0, len(parts) - 1}
    signals = ('应', '须', '不得', '评分', '交付', '工期', '质量', '验收', '风险', '成果')
    for index, part in enumerate(parts):
        if re.search(r'\d', part) or any(term in part for term in signals):
            keep.add(index)
    target = max(int(len(text) * .70), 180)
    for index, part in enumerate(parts):
        if sum(len(parts[i]) for i in keep) >= target:
            break
        keep.add(index)
    result = ''.join(parts[i] for i in sorted(keep))
    return result if len(result) < len(text) else text


def make_concise(path: Path) -> dict:
    doc = Document(path)
    before = chars(doc)
    changed = 0
    for p in doc.paragraphs:
        if p.style.name.startswith('Heading') or not p.text.strip() or '【待' in p.text:
            continue
        shorter = compact(p.text)
        if shorter != p.text:
            p.text = shorter
            changed += 1
    doc.save(path)
    return {'before_chars': before, 'after_chars': chars(doc), 'edited_paragraphs': changed,
            'method': '原句摘取；标题、表格及待核字段保留'}


def checked_quote(path: Path | None, manifest: dict) -> dict | None:
    if path is None:
        return None
    quote = read_json(path)
    required = ('id', 'amount_yuan', 'currency', 'confirmed', 'project', 'issuer', 'source')
    if any(key not in quote for key in required):
        raise ValueError('报价文件缺少必填字段：' + ', '.join(required))
    if quote['confirmed'] is not True or quote['currency'] != 'CNY':
        raise ValueError('仅接收已确认的人民币本次报价')
    if quote['project'] != manifest.get('project'):
        raise ValueError('报价项目名称与 3.2.2 基线不一致')
    amount = float(quote['amount_yuan'])
    if not 0 < amount < 1e13:
        raise ValueError('报价金额无效')
    if quote.get('tender_sha256') != manifest.get('tender_sha256'):
        raise ValueError('报价文件必须绑定本次招标文件 SHA-256')
    if not str(quote['source']).strip() or not str(quote['issuer']).strip():
        raise ValueError('报价来源和确认人不能为空')
    return quote


def apply_quote(path: Path, quote: dict) -> int:
    doc = Document(path)
    replaced = 0
    for table in doc.tables:
        for row in table.rows:
            if len(row.cells) < 2:
                continue
            label = row.cells[0].text
            if '投标总价（小写）' in label:
                row.cells[1].text = f"{float(quote['amount_yuan']):,.2f} 元（报价方案 {quote['id']}；待人工核对招标格式）"
                replaced += 1
            elif '投标总价（大写）' in label and quote.get('amount_uppercase'):
                row.cells[1].text = str(quote['amount_uppercase'])
                replaced += 1
    doc.save(path)
    if not replaced:
        raise ValueError('报价函中没有找到投标总价字段；未写入报价')
    return replaced


def run(args) -> dict:
    source, output = args.baseline.resolve(), args.output.resolve()
    if not source.is_dir():
        raise FileNotFoundError(source)
    if source == output or source in output.parents or output in source.parents:
        raise ValueError('输出目录须与基线目录分离')
    if output.exists():
        raise FileExistsError(f'输出目录已存在：{output}')
    manifest_path = source / '3.2.2-生成清单.json'
    matrix_path = source / '3.2.2-招标要求响应矩阵.json'
    if not manifest_path.is_file() or not matrix_path.is_file():
        raise ValueError('输入目录不是完整的 3.2.2 输出')
    manifest = read_json(manifest_path)
    if manifest.get('stage') != '3.2.2':
        raise ValueError('基线阶段不匹配')
    report = Path(args.report).resolve() if args.report else None
    if report and not report.is_file():
        raise FileNotFoundError(report)
    if report:
        report_hash = read_json(report).get('source_sha256')
        if report_hash != manifest.get('tender_sha256'):
            raise ValueError('3.2.1 报告与 3.2.2 基线的招标文件 SHA-256 不一致')
    files = sorted(source.glob('*_工作稿.docx'))
    if not files:
        raise ValueError('3.2.2 基线没有 Word 工作稿')
    quote = checked_quote(args.quote, manifest)
    if quote and not any(p.name == '报价函_工作稿.docx' for p in files):
        raise ValueError('基线没有报价函，不能采用报价方案')
    output.mkdir(parents=True)
    baseline_hash = digest(manifest_path)
    results = {}
    for role in ROLES:
        dest = output / role
        dest.mkdir()
        for item in files:
            shutil.copy2(item, dest / item.name)
        item_result = {'role': role, 'source_manifest_sha256': baseline_hash,
                       'documents': [p.name for p in files], 'status': 'draft_needs_review'}
        if role == 'concise':
            tech = dest / '技术标_工作稿.docx'
            item_result['technical_edit'] = make_concise(tech) if tech.exists() else {'status': 'no_technical_volume'}
        if role == 'competitive':
            item_result['quote'] = {'status': 'pending_confirmed_quote'}
            if quote:
                price = dest / '报价函_工作稿.docx'
                if not price.exists():
                    raise ValueError('基线没有报价函，不能采用报价方案')
                item_result['quote'] = {'status': 'confirmed_source', 'id': quote['id'],
                                        'amount_yuan': quote['amount_yuan'], 'source': quote['source'],
                                        'issuer': quote['issuer'], 'fields_written': apply_quote(price, quote)}
            else:
                item_result['status'] = 'quote_pending'
        if report:
            bid_dir = args.project_root / '03_AGENT' / 'local_service_bid_01'
            sys.path.insert(0, str(bid_dir))
            from tender_compliance_check_323 import run as compliance_run
            result = compliance_run(report, matrix_path, None, dest, None, None)
            (dest / '3.2.3-逐版符合性预检查.json').write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            item_result['compliance'] = result['coverage']
        item_result['file_sha256'] = {p.name: digest(p) for p in sorted(dest.glob('*.docx'))}
        (dest / '3.2.4-版本清单.json').write_text(
            json.dumps(item_result, ensure_ascii=False, indent=2), encoding='utf-8')
        results[role] = item_result
    comparison = []
    base_hashes = results['standard']['file_sha256']
    for role in ('concise', 'competitive'):
        for name, value in results[role]['file_sha256'].items():
            comparison.append({'version': role, 'document': name,
                               'changed_from_standard': value != base_hashes.get(name),
                               'status': results[role]['status']})
    with (output / '3.2.4-三版本对比.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=comparison[0].keys())
        writer.writeheader(); writer.writerows(comparison)
    summary = {'stage': '3.2.4', 'source': str(source), 'output': str(output),
               'baseline_manifest_sha256': baseline_hash, 'versions': results,
               'comparison': comparison, 'scope': '第一版三版本工作稿；精简版为原句摘取，低价竞标版只采用已确认报价。所有版本须人工核对。'}
    (output / '3.2.4-三版本总览.json').write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'output': str(output), 'versions': list(results),
            'changed_files': sum(row['changed_from_standard'] for row in comparison),
            'competitive_status': results['competitive']['status']}


def main():
    p = argparse.ArgumentParser(description='从 3.2.2 工作稿派生三版本并逐版预检查')
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--project-root', type=Path, default=Path(__file__).resolve().parents[2])
    p.add_argument('--report', type=Path, help='3.2.1 报告；提供后运行 3.2.3 逐版预检查')
    p.add_argument('--quote', type=Path, help='本次已确认报价 JSON；未提供则低价竞标版标为报价待确认')
    args = p.parse_args()
    print(json.dumps(run(args), ensure_ascii=False))


if __name__ == '__main__':
    main()
