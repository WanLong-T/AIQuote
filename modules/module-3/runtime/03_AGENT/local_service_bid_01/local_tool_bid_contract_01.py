"""A02确定性任务契约；不解析文档、不判断证据支持、不执行模型。"""
from copy import deepcopy
from local_tool_agent_protocol_01 import schema_check, ProtocolError
from local_tool_bid_store_01 import digest
from local_tool_bid_task_01 import validate_task, task_view, MATERIAL_CATEGORIES, TASK_TYPES


def obj(properties):
    return {'type':'object','properties':properties,'required':list(properties),'additionalProperties':False}


TEXT={'type':'string','minLength':1,'maxLength':8000}
ID={'type':'string','minLength':1,'maxLength':2000}
OPTIONAL_TEXT={'type':['string','null'],'minLength':1,'maxLength':8000}
CATEGORIES=['qualification','scoring','rejection','personnel','experience','duration','format','other']
SOURCE=obj({'document_id':ID,'revision':{'type':'integer','minimum':1},'chunk_id':ID,'location':TEXT,'quote':TEXT})
CONDITION=obj({'field':ID,'operator':{'type':'string','enum':['eq','ne','lt','le','gt','ge']},
               'raw_value':TEXT,'normalized_value':OPTIONAL_TEXT,'unit':OPTIONAL_TEXT})
CONDITION['type']=['object','null']
CANDIDATE=obj({'candidate_id':ID,'category':{'type':'string','enum':CATEGORIES},'text':TEXT,
               'source':SOURCE,'proposed_condition':CONDITION,'review_status':{'type':'string','enum':['pending']}})
OUTPUT_SCHEMA=obj({'schema_version':{'type':'integer','enum':[1]},'task_id':ID,'input_snapshot_id':ID,
                   'candidates':{'type':'array','maxItems':2000,'items':CANDIDATE}})
CONTRACT_ID='requirements_candidate.v1'
MATERIAL_CONTRACT_ID = 'material_candidate.v1'
MATERIAL_ATTRIBUTES = obj({key: OPTIONAL_TEXT for key in ('identifier', 'issuer', 'issued_on', 'valid_until')})
MATERIAL_ATTRIBUTES['properties'].update({key: OPTIONAL_TEXT for key in
                                         ('completion_date', 'project_role', 'authorized_person', 'signed_on')})
MATERIAL_CANDIDATE = obj({'candidate_id': ID, 'category': {'type': 'string', 'enum': MATERIAL_CATEGORIES},
                          'name': TEXT, 'subject': OPTIONAL_TEXT, 'source': SOURCE,
                          'attributes': MATERIAL_ATTRIBUTES,
                          'review_status': {'type': 'string', 'enum': ['pending']}})
MATERIAL_OUTPUT_SCHEMA = obj({**OUTPUT_SCHEMA['properties'],
                              'candidates': {'type': 'array', 'maxItems': 2000, 'items': MATERIAL_CANDIDATE}})


def contract(identity):
    if identity not in (CONTRACT_ID, MATERIAL_CONTRACT_ID):raise ProtocolError('contract_unknown','尚未实现该输出契约')
    task_type = 'extract_materials' if identity == MATERIAL_CONTRACT_ID else 'extract_requirements'
    schema=deepcopy(MATERIAL_OUTPUT_SCHEMA if task_type == 'extract_materials' else OUTPUT_SCHEMA)
    return {'contract_id':identity,'schema_version':1,'schema_sha256':digest(schema),'schema':schema,
            'task_type':task_type,'input_purposes':list(TASK_TYPES[task_type]['input_purposes']),
            'supported_suffixes':['.pdf','.docx','.xlsx','.txt'],
            'confirmation_required':True,'model_ready':False,
            'limits':['结构校验不证明引文存在或语义正确','原文、片段、数值与冲突校核属于A03/A05',
                      '扫描件、加密文件和公式缓存可用性须由A03确认','不支持的条件保持null或人工处理']}


def check_task(store,saved):
    config=validate_task(saved['data']['config']);view=task_view(store,saved['id'],saved['revision'])
    issues=list(view['current_blockers'])
    def issue(code,message):issues.append({'code':code,'message':message})
    if view['historical']:issue('task_version_stale','任务已有新版本，历史任务不发放后续执行凭据')
    if view['effective_status']!='prepared':issue('task_not_prepared','须先由A01准备有效输入快照')
    snapshot=saved['data'].get('input_snapshot')
    if snapshot:
        contents={'scope':snapshot['scope'],'documents':snapshot['documents']}
        if not snapshot.get('complete') or digest(contents)!=snapshot.get('snapshot_sha256'):
            issue('snapshot_invalid','固定快照不完整或内容指纹不符')
    if saved['data']['config_sha256']!=digest(config):issue('config_invalid','任务配置指纹不符')
    descriptor=contract(config['output_contract'])
    for ref in config['inputs']:
        material=store.load('material',ref['document_id'],ref['revision']) if not any(
            i.get('code')=='input_not_found' and i.get('document_id')==ref['document_id'] for i in issues) else None
        if material and material['data']['file']['suffix'].lower() not in descriptor['supported_suffixes']:
            issue('input_format_unsupported','文件类型尚不适用于本流程：'+ref['document_id'])
    identity=saved['id'];version=saved['revision']
    return {'passed':not issues,'task_id':identity,'task_revision':version,'task_type':config['task_type'],
            'config_id':f"bid:config:{identity}:{version}:{saved['data']['config_sha256']}",
            'input_snapshot_id':f"bid:snapshot:{identity}:{version}:{snapshot['snapshot_sha256']}" if snapshot else None,
            'contract_id':descriptor['contract_id'],'contract_sha256':descriptor['schema_sha256'],
            'issues':issues,'model_ready':False,'next_stage':'A03',
            'note':'passed只表示本次固定任务契约和资料适用性通过；未解析、未提取、未确认、未写入D系列。'}


def check_output(value,task_report,config):
    material_task = config.get('output_contract') == MATERIAL_CONTRACT_ID
    schema_check(value,MATERIAL_OUTPUT_SCHEMA if material_task else OUTPUT_SCHEMA,'candidate_output')
    issues=[]
    def issue(code,message):issues.append({'code':code,'message':message})
    if value['task_id']!=task_report['task_id']:issue('candidate_task_mismatch','候选绑定了其他任务')
    if value['input_snapshot_id']!=task_report['input_snapshot_id']:issue('candidate_snapshot_mismatch','候选未绑定当前固定快照')
    documents={(r['document_id'],r['revision']) for r in config['inputs']};seen=set()
    for row in value['candidates']:
        if row['candidate_id'] in seen:issue('candidate_id_duplicate','候选编号重复：'+row['candidate_id'])
        seen.add(row['candidate_id'])
        if row['category'] not in config['check_scope']:issue('candidate_category_out_of_scope','候选类别超出任务检查范围')
        if (row['source']['document_id'],row['source']['revision']) not in documents:
            issue('candidate_document_out_of_scope','候选引用了未选资料或版本')
    return {'structure_passed':True,'binding_passed':not issues,'issues':issues,
            'candidate_count':len(value['candidates']),'evidence_checked':False,'semantic_checked':False,
            'formal_write_allowed':False,'review_status':'pending',
            'note':'空候选不代表无要求；A07须独立验收覆盖率。字符串规范值仍需A05校核，不能直接用于评分。'}


def handle_a02(context,request):
    op=request['operation'];payload=request['payload'];issues=[];refs={};task_id=request['task_id']
    if op=='contract.get':
        data=contract(payload['contract_id']);kind='task_contract'
    else:
        if any(ref['kind']=='task' and 'revision' not in ref for ref in request['input_refs']):
            raise ProtocolError('revision_required','A02须显式引用固定任务版本')
        saved=context.task()
        report=context.tool('task.read',check_task,context.store,saved)
        issues=list(report['issues']);data=report;kind='task_contract_validation'
        if op=='validate_output':
            value=context.json_file(payload['output_ref'])
            output=check_output(value,report,saved['data']['config'])
            issues+=output['issues'];data={'task_validation':report,'output_validation':output};kind='candidate_contract_validation'
        refs={k:report[k] for k in ('config_id','input_snapshot_id')}
    return {'result_type':kind,'data':data,'task_id':task_id,'business_state':'blocked' if issues else 'contract_validated',
            'issues':issues,'status':'blocked' if issues else 'completed','refs':refs}
