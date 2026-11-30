"""Route tender clauses and supply generic evidence-retrieval hints.

These hints select source material; they never establish a qualification fact.
"""
import re


FAMILIES = {
    'registration': ('营业执照', '统一社会信用代码', '登记机关', '企业名称'),
    'admission': ('准入备案', '准入证书', '准入库', '资格准入'),
    'finance': ('审计报告', '财务报表', '资产负债表', '利润表', '现金流量表'),
    'credit': ('信用中国', '失信被执行人', '重大税收违法', '严重违法失信',
               '政府采购严重违法', '查询结果', '没有找到', '没有相关记录'),
    'performance': ('类似项目合同', '合同签订', '合同关键页', '项目业绩',
                    'BIM', 'CIM', '数字化运维', '项目负责人'),
    'personnel': ('项目负责人', '研发人员', '人员表', '拟投入', '学历',
                  '毕业证', '社保', '社会保险', '合同项目人员'),
}


def route(requirement):
    """Keep operational and vague clauses out of document qualification verdicts."""
    text = requirement['text']
    if (re.search(r'平台.*(?:注册|报名)|(?:注册|报名).*平台|办理CA锁|CA锁.*(?:签章|加密|解密)', text)
            or re.search(r'投标文件.*(?:传输|上传).*(?:截止|放弃)|开标后.*解密.*(?:无效|分钟)', text)):
        return 'platform_process'
    if re.search(r'具备承担(?:本|该).{0,20}(?:项目|工作)的能力', text) and not re.search(
            r'资质|证书|业绩|人员|人数|等级|金额|日期', text):
        return 'broad_statement'
    if '良好的财务状况' in text and '资金保障能力' in text and not re.search(r'资产负债率|营业收入|净利润|\d+%', text):
        return 'financial_analysis'
    if '不得参与同一个包件' in text and re.search(r'母公司|控股|法定代表人', text):
        return 'cross_bidder_relation'
    return 'document_review'


def families(requirement):
    text = requirement['text']
    selected = set()
    if re.search(r'法人|合法注册|营业执照|统一社会信用代码', text):
        selected.add('registration')
    if re.search(r'准入|备案', text):
        selected.add('admission')
    if re.search(r'财务|资金|资产', text):
        selected.add('finance')
    if re.search(r'失信|信用|违法记录|信誉', text):
        selected.add('credit')
    if re.search(r'业绩|合同|研发类项目', text):
        selected.add('performance')
    if re.search(r'人员|负责人|学历|社保', text):
        selected.add('personnel')
    return selected


def evidence_families(body, context=''):
    """Index material under every relevant family. Context is a search hint."""
    search_text = (body + '\n' + context).lower()
    labels = {family for family, terms in FAMILIES.items()
              if any(term.lower() in search_text for term in terms)}
    if 'performance' in labels and re.search(r'合同|业主证明', body):
        if re.search(r'负责人|项目人员', search_text):
            labels.add('personnel')
    return labels


def evidence_priority(family, chunk, context):
    body = chunk['text']
    if family == 'admission' and re.search(r'准入证|资格准入', body) and re.search(r'\d{5,}', body):
        return 2
    if family == 'registration':
        if '统一社会信用代码' in body and '营业执照' in body + context:
            return 2
        if re.search(r'居民身份证|公民身份号码', body):
            return -1
    if re.search(r'截图|复印件|附件', body) and len(body.strip()) < 65:
        return -1
    return 0


def anchor_score(requirement, body):
    score = 0
    for family in families(requirement):
        hits = sum(term.lower() in body.lower() for term in FAMILIES[family])
        score += min(hits, 3) * 1.6
    return score


def negative_registry(requirement):
    text = requirement['text']
    if not re.search(r'失信|严重违法|黑名单', text):
        return None
    if '政府采购' in text:
        return ('政府采购', '严重违法失信')
    if '税收' in text:
        return ('税收', '重大税收违法')
    if '被执行人' in text:
        return ('被执行人', '法院')
    if '企业名单' in text:
        return ('企业名单', '严重违法失信')
    return None
