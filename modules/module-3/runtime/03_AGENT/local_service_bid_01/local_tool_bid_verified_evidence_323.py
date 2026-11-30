"""Deterministic checks for human-confirmed tender rules and source-bound evidence.

No OCR text or historic bid paragraph is promoted to a verified company fact.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import date
from pathlib import Path


KINDS = {'certificate', 'experience', 'personnel', 'signature'}


def ocr_candidates(database):
    """Surface local RapidOCR text as leads; never mark fields confirmed."""
    connection = sqlite3.connect(f'file:{Path(database).resolve().as_posix()}?mode=ro', uri=True)
    try:
        rows = connection.execute('''SELECT i.sha256,i.file_name,i.review_status,r.text,r.confidence
                                     FROM images i JOIN reads r ON r.sha256=i.sha256
                                     WHERE r.engine='rapidocr' ''').fetchall()
    finally:
        connection.close()
    out = []
    for digest, name, review, content, confidence in rows:
        text = str(content or '')
        hints = []
        for label, pattern in [('certificate', r'营业执照|资质证书|准入证书|许可证'),
                               ('experience', r'合同|验收报告|验收证明'),
                               ('personnel', r'社保|社会保险|职称|工程师')]:
            if re.search(pattern, text):
                hints.append(label)
        dates = re.findall(r'20\d{2}[年./-]\d{1,2}[月./-]\d{1,2}日?', text)
        out.append({'sha256': digest, 'file_name': name, 'ocr_review_status': review,
                    'confidence': confidence, 'type_hints': hints, 'date_candidates': dates[:12],
                    'text_excerpt': text[:800], 'status': 'candidate_only'})
    return out


def _date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _source_ok(record):
    source = record.get('source') or {}
    raw = source.get('path')
    expected = str(source.get('sha256') or '').lower()
    if not raw or len(expected) != 64:
        return False, '缺少来源路径或 SHA-256'
    path = Path(raw)
    if not path.is_file():
        return False, '来源文件不存在'
    if _sha(path).lower() != expected:
        return False, '来源文件与登记哈希不一致'
    if record.get('review') != 'confirmed':
        return False, '字段尚未人工核对原件'
    return True, ''


def _signature(pdf_path, trust_roots):
    try:
        from pyhanko.pdf_utils.reader import PdfFileReader
        from pyhanko.sign.validation import validate_pdf_signature
        from pyhanko_certvalidator import ValidationContext
        from pyhanko.keys import load_certs_from_pemder
        roots = []
        for path in trust_roots:
            roots.extend(load_certs_from_pemder(path))
        with Path(pdf_path).open('rb') as stream:
            reader = PdfFileReader(stream)
            signatures = reader.embedded_signatures
            if not signatures:
                return {'status': 'no_digital_signature', 'count': 0}
            if not roots:
                return {'status': 'trust_roots_required', 'count': len(signatures)}
            vc = ValidationContext(trust_roots=roots, allow_fetching=False)
            rows = []
            for sig in signatures:
                result = validate_pdf_signature(sig, vc)
                rows.append({'intact': bool(result.intact), 'trusted': bool(result.trusted),
                             'valid': bool(result.valid)})
            return {'status': 'validated' if all(x['valid'] for x in rows) else 'signature_invalid',
                    'count': len(rows), 'signatures': rows}
    except ImportError:
        return {'status': 'validator_not_installed'}
    except Exception as exc:
        return {'status': 'validation_failed', 'error_type': type(exc).__name__}


def _check(rule, records, deadline, trust_roots):
    kind = rule['kind']
    candidates = [r for r in records if r.get('kind') == kind]
    source_issues = []
    verified = []
    for row in candidates:
        ok, issue = _source_ok(row)
        if ok:
            verified.append(row)
        else:
            source_issues.append({'id': row.get('id'), 'reason': issue})
    result = {'requirement_id': rule['requirement_id'], 'kind': kind,
              'status': 'manual_review_required', 'matched_record_ids': [],
              'source_issues': source_issues, 'reason': '缺少经过核对的对应原件'}
    if kind == 'certificate':
        matching = [r for r in verified if r.get('certificate_type') == rule.get('certificate_type')
                    and (not rule.get('subject') or r.get('subject') == rule['subject'])
                    and (not rule.get('specialty') or r.get('specialty') == rule['specialty'])]
        for row in matching:
            start, end = _date(row.get('valid_from')), _date(row.get('valid_until'))
            if not start or not end or not deadline:
                result['reason'] = '证书或投标截止日期字段不完整'
                continue
            if start <= deadline <= end:
                result.update(status='supported', matched_record_ids=[row['id']], reason='证书主体、类别、专业和有效期与已确认规则匹配')
                break
            result.update(status='conflict', matched_record_ids=[row['id']], reason='证书在投标截止日不处于有效期内')
        if not matching and verified:
            result['reason'] = '有已核对证书，但类别、主体或专业不匹配'
    elif kind == 'experience':
        projects = {}
        for row in verified:
            projects.setdefault(row.get('project_id'), []).append(row)
        valid_projects = []
        for project_id, group in projects.items():
            if not project_id or not {'contract', 'acceptance'} <= {x.get('document_type') for x in group}:
                continue
            contracts = [x for x in group if x.get('document_type') == 'contract']
            acceptances = [x for x in group if x.get('document_type') == 'acceptance']
            for contract in contracts:
                if rule.get('subject') and contract.get('subject') != rule['subject']:
                    continue
                if rule.get('project_type') and contract.get('project_type') != rule['project_type']:
                    continue
                if rule.get('minimum_amount') is not None and float(contract.get('amount') or 0) < float(rule['minimum_amount']):
                    continue
                if rule.get('start_date') and (_date(contract.get('contract_date')) or date.min) < _date(rule['start_date']):
                    continue
                accepted = [x for x in acceptances if x.get('subject') == contract.get('subject')
                            and (not deadline or (_date(x.get('acceptance_date')) and
                                                 _date(x['acceptance_date']) <= deadline))]
                if accepted:
                    valid_projects.append((project_id, contract['id'], accepted[0]['id']))
        if len(valid_projects) >= int(rule.get('minimum_count', 1)):
            result.update(status='supported', matched_record_ids=[i for row in valid_projects for i in row[1:]],
                          reason='同一项目的合同与验收原件成对，数量及已确认条件满足')
        elif verified:
            result['reason'] = '已核对材料不足以组成满足数量和条件的合同—验收对'
    elif kind == 'personnel':
        certs = [r for r in verified if r.get('document_type') == 'certificate'
                 and r.get('role') == rule.get('role')
                 and (not rule.get('certificate_type') or r.get('certificate_type') == rule['certificate_type'])]
        months = set(rule.get('insurance_months') or [])
        for cert in certs:
            if deadline and (not _date(cert.get('valid_until')) or _date(cert['valid_until']) < deadline):
                continue
            related = [r for r in verified if r.get('document_type') == 'social_insurance'
                       and r.get('person_id') == cert.get('person_id')
                       and r.get('employer') == rule.get('employer')]
            covered = {m for r in related for m in r.get('months', [])}
            if related and months and months <= covered and (not rule.get('subject') or cert.get('subject') == rule['subject']):
                result.update(status='supported', matched_record_ids=[cert['id']] + [x['id'] for x in related],
                              reason='同一人员的证书、缴纳主体和要求月份有已核对原件支持')
                break
        if result['status'] != 'supported' and verified:
            result['reason'] = '人员证书与社保月份、缴纳主体或人员身份尚未形成完整对应'
    elif kind == 'signature':
        pdfs = [r for r in verified if r.get('source', {}).get('path', '').lower().endswith('.pdf')]
        for row in pdfs:
            checked = _signature(row['source']['path'], trust_roots)
            result['signature_validation'] = checked
            if checked['status'] == 'validated':
                result.update(status='supported', matched_record_ids=[row['id']],
                              reason='PDF 数字签名及指定信任链验证通过；签署权限仍需人工核对')
                break
            if checked['status'] == 'signature_invalid':
                result.update(status='conflict', matched_record_ids=[row['id']], reason='PDF 数字签名验证未通过')
            else:
                result['reason'] = '未能完成可信数字签名验证；扫描章或手写签名需人工核对'
    return result


def evaluate(ruleset, register):
    rules = ruleset.get('requirements') or []
    records = register.get('records') or []
    ids = [r.get('requirement_id') for r in rules]
    if not rules or len(ids) != len(set(ids)) or any(r.get('kind') not in KINDS for r in rules):
        raise ValueError('结构化规则为空、编号重复或检查类型无效')
    deadline = _date(ruleset.get('bid_deadline'))
    trust_roots = [str(x) for x in ruleset.get('trusted_root_certificates') or []]
    rows = [_check(rule, records, deadline, trust_roots) for rule in rules]
    complete = bool(ruleset.get('confirmed') and ruleset.get('scope_full') and
                    ruleset.get('tender_sha256') and deadline and
                    all(x['status'] == 'supported' for x in rows))
    return {'checks': rows, 'qualification_precheck': 'supported_by_verified_records' if complete else 'manual_review_required',
            'rule_set_confirmed': bool(ruleset.get('confirmed')), 'scope_full': bool(ruleset.get('scope_full'))}
