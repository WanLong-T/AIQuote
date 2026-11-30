"""A01任务草案与固定输入快照；后续A02—A04尚未执行。"""
from copy import deepcopy
from uuid import uuid4
from local_tool_bid_store_01 import required,strings,revision,digest
from local_tool_bid_material_01 import inspect_file

TASK_TYPES={'extract_requirements':{'input_purposes':['tender','addendum'],
    'output_contract':'requirements_candidate.v1','contract_status':'planned_A02',
    'execution_status':'offline_configuration_only','description':'资格、评分、否决等要求提取任务配置'},
    'extract_materials':{'input_purposes':['enterprise_proof'],
    'output_contract':'material_candidate.v1','contract_status':'implemented',
    'execution_status':'requires_A08','description':'企业证明材料提取任务配置'}}
MATERIAL_CATEGORIES = ['enterprise_qualification', 'personnel', 'experience', 'authorization', 'other']


def validate_task(config):
    if not isinstance(config,dict) or set(config)-{'schema_version','name','task_type','scope','inputs','output_contract','check_scope','focus','note','enterprise_subject'}:raise ValueError('任务配置包含未知字段或操作')
    data=deepcopy(config)
    if type(data.get('schema_version')) is not int or data['schema_version']!=1:raise ValueError('任务schema_version须为1')
    required(data,'name')
    if data.get('task_type') not in TASK_TYPES:raise ValueError('任务类型尚未支持，不能将自由需求转换为任意操作')
    if data.get('output_contract')!=TASK_TYPES[data['task_type']]['output_contract']:raise ValueError('输出契约名称不符合本任务声明')
    material_task = data['task_type'] == 'extract_materials'
    if material_task:
        required(data, 'enterprise_subject')
    elif 'enterprise_subject' in data:
        raise ValueError('仅企业材料任务支持enterprise_subject')
    scope=data.get('scope')
    if not isinstance(scope,dict) or set(scope)-{'status','project_id','section_id','round_id'} or scope.get('status') not in ('pending','confirmed'):raise ValueError('任务范围无效')
    for key in ('project_id','section_id','round_id'):
        if scope.get(key) is not None:required(scope,key)
        scope.setdefault(key,None)
    if scope['status']=='confirmed':
        for key in ('project_id','section_id','round_id'):required(scope,key)
    inputs=data.get('inputs')
    if not isinstance(inputs,list) or not inputs or len(inputs)>200:raise ValueError('任务必须明确1—200份输入资料及版本')
    seen=set()
    for row in inputs:
        if not isinstance(row,dict) or set(row)!={'document_id','revision'}:raise ValueError('输入须且仅须提供document_id及revision')
        key=required(row,'document_id');revision(row.get('revision'))
        if key in seen:raise ValueError('同一任务不能重复引用文件或混用其多个版本')
        seen.add(key)
    scope_items=strings(data.get('check_scope'),'check_scope')
    categories = set(MATERIAL_CATEGORIES) if material_task else {'qualification','scoring','rejection','personnel','experience','duration','format','other'}
    if not scope_items or set(scope_items)-categories:raise ValueError('须明确支持的检查范围')
    strings(data.get('focus',[]),'focus');data.setdefault('focus',[])
    if data.get('note') is not None and (not isinstance(data['note'],str) or len(data['note'])>4000):raise ValueError('任务备注格式无效')
    return data


def check_inputs(store,db,config):
    blockers=[];documents=[];selected={r['document_id']:r['revision'] for r in config['inputs']};scope=config['scope']
    def block(code,identity,message):blockers.append({'code':code,'document_id':identity,'message':message})
    material_task = config['task_type'] == 'extract_materials'
    if scope['status']!='confirmed':block('task_scope_pending',None,'任务项目、标段或轮次归属仍待确认')
    for ref in config['inputs']:
        identity=ref['document_id']
        try:
            saved=store._load(db,'material',identity,ref['revision']);latest=store._load(db,'material',identity)
        except ValueError:
            block('input_not_found',identity,'所选资料或版本不存在');continue
        data=saved['data'];doc_scope=data['scope']
        if latest['revision']!=ref['revision']:block('input_version_stale',identity,'已有新版本，须人工核对后修订任务')
        if data['purpose'] not in TASK_TYPES[config['task_type']]['input_purposes']:block('input_purpose_mismatch',identity,'资料用途与任务类型不符')
        if material_task and data.get('subject') != config['enterprise_subject']:
            block('input_subject_mismatch', identity, '证明资料登记主体与任务企业主体不一致')
        if doc_scope['status']!='confirmed':block('input_scope_pending',identity,'资料适用范围仍待确认')
        elif material_task and doc_scope['kind']=='enterprise':pass
        elif doc_scope['kind']!='case' or doc_scope['project_id']!=scope['project_id'] or scope['section_id'] not in doc_scope['section_ids'] or doc_scope['round_id']!=scope['round_id']:
            block('input_scope_mismatch',identity,'资料不适用于本任务项目、标段或轮次')
        intact=inspect_file(store,data)
        if not intact['intact']:block('input_file_changed',identity,'所存文件缺失、损坏或哈希变化')
        for relation in data['relations']:
            if relation['kind']=='supplements' and selected.get(relation['document_id'])!=relation['revision']:block('supplement_base_missing',identity,'补充文件的指定正文版本未纳入输入')
        documents.append({'document_id':identity,'revision':saved['revision'],'metadata_sha256':saved['sha256'],
                          'file_sha256':data['file']['sha256'],'bytes':data['file']['bytes'],'source_version':data['source_version'],
                          'name':data['name'],'purpose':data['purpose'],'scope':deepcopy(doc_scope),'relations':deepcopy(data['relations']),
                          'parse_status':data['parse_status'],'parse_coverage':data['parse_coverage']})
    # 仅在适用范围内检查最新资料声明的整份替换；未确认关系不自动推断。
    latest_ids=db.execute("SELECT id,MAX(revision) FROM bid_snapshots WHERE kind='material' GROUP BY id").fetchall()
    for identity,version in latest_ids:
        doc=store._load(db,'material',identity,version)['data'];ds=doc['scope']
        applicable=ds['status']=='confirmed' and ds['kind']=='case' and ds['project_id']==scope['project_id'] and ds['round_id']==scope['round_id'] and scope['section_id'] in ds['section_ids']
        if material_task and ds['kind']=='enterprise':
            applicable = ds['status']=='confirmed' and doc.get('subject')==config['enterprise_subject']
        if not applicable:continue
        for relation in doc['relations']:
            target=relation['document_id']
            if relation['kind']=='replaces' and selected.get(target)==relation['revision']:block('input_document_replaced',target,'适用范围内已有明确的整份替换文件，须重新选择资料')
    return documents,blockers


def save_task(store,config,identity=None,expected_revision=0):
    config=validate_task(config);identity=identity or 'TASK-'+uuid4().hex
    if type(expected_revision) is not int or expected_revision<0:raise ValueError('预期版本须为非负整数')
    with store.connect(write=True) as db:
        db.execute('BEGIN IMMEDIATE')
        if expected_revision:
            old=store._load(db,'task',identity)
            if old['revision']!=expected_revision:raise ValueError('任务版本已变化')
            if old['data']['status']=='cancelled':raise ValueError('已取消任务不恢复，请新建任务')
            old_scope=old['data']['config']['scope']
            for key in ('project_id','section_id','round_id'):
                if old_scope.get(key) and old_scope[key]!=config['scope'].get(key):raise ValueError('任务不能改属其他项目标段或轮次，请新建任务')
        documents,blockers=check_inputs(store,db,config)
        data={'task_id':identity,'config':config,'config_sha256':digest(config),'status':'draft','input_snapshot':None,
              'preflight_blockers':blockers,'execution_stage':'A01_offline','model_ready':False,
              'contract_status':TASK_TYPES[config['task_type']]['contract_status'],'next_stage':'A02契约与A03解析尚待实现'}
        return store.append(db,'task',identity,data,expected_revision)


def prepare_task(store,identity,expected_revision):
    with store.connect(write=True) as db:
        db.execute('BEGIN IMMEDIATE');saved=store._load(db,'task',identity)
        if saved['revision']!=expected_revision:raise ValueError('任务版本已变化')
        if saved['data']['status']!='draft':raise ValueError('仅草案可以准备；已准备、阻塞或取消任务请查询或修订，不能重复执行')
        data=deepcopy(saved['data']);documents,blockers=check_inputs(store,db,data['config'])
        data['status']='blocked' if blockers else 'prepared';data['preflight_blockers']=blockers
        data['input_snapshot']={'scope':deepcopy(data['config']['scope']),'documents':documents,'complete':not blockers,
                                'snapshot_sha256':digest({'scope':data['config']['scope'],'documents':documents})}
        return store.append(db,'task',identity,data,expected_revision)


def cancel_task(store,identity,expected_revision,reason):
    required({'reason':reason},'reason')
    with store.connect(write=True) as db:
        db.execute('BEGIN IMMEDIATE');saved=store._load(db,'task',identity)
        if saved['revision']!=expected_revision:raise ValueError('任务版本已变化')
        if saved['data']['status']=='cancelled':raise ValueError('任务已经取消')
        data=deepcopy(saved['data']);data['status']='cancelled';data['cancel_reason']=reason
        return store.append(db,'task',identity,data,expected_revision)


def task_view(store,identity,version=None):
    with store.connect() as db:
        saved=store._load(db,'task',identity,version);latest=store._load(db,'task',identity)
        documents,blockers=check_inputs(store,db,saved['data']['config'])
        snapshot=saved['data'].get('input_snapshot')
        if snapshot:
            frozen={r['document_id']:r for r in snapshot['documents']}
            for current in documents:
                old=frozen.get(current['document_id'])
                if old and old!=current:blockers.append({'code':'frozen_input_changed','document_id':current['document_id'],'message':'输入元数据或文件快照发生变化，须重新核对'})
        effective=saved['data']['status']
        if effective=='prepared' and blockers:effective='stale'
        return {**saved,'effective_status':effective,'current_blockers':blockers,'current_revision':latest['revision'],
                'historical':saved['revision']!=latest['revision'],'model_ready':False,
                'scope_note':'prepared仅表示A01输入快照已准备，后续契约、解析和模型执行均未完成；任何正式档案均未写入。'}
