"""统一Agent外层协议；业务候选契约仍由后续A02负责。"""
import re
from local_tool_bid_store_01 import encode

REQUEST_ID=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$')


class ProtocolError(ValueError):
    def __init__(self,code,message):super().__init__(message);self.code=code


def schema_check(value,schema,path='request'):
    types=schema.get('type')
    if types is not None:
        types=[types] if isinstance(types,str) else types
        actual='null' if value is None else 'boolean' if type(value) is bool else 'integer' if type(value) is int else 'string' if isinstance(value,str) else 'array' if isinstance(value,list) else 'object' if isinstance(value,dict) else 'unsupported'
        if actual not in types:raise ProtocolError('schema_invalid',path+'类型不符')
    if 'enum' in schema and value not in schema['enum']:raise ProtocolError('schema_invalid',path+'枚举无效')
    if isinstance(value,dict):
        properties=schema.get('properties',{})
        if any(key not in value for key in schema.get('required',[])):raise ProtocolError('schema_invalid',path+'缺少必填字段')
        if schema.get('additionalProperties') is False and set(value)-set(properties):raise ProtocolError('schema_invalid',path+'包含未知字段')
        for key,item in value.items():
            if key in properties:schema_check(item,properties[key],path+'.'+key)
    if isinstance(value,list):
        if not schema.get('minItems',0)<=len(value)<=schema.get('maxItems',10000):raise ProtocolError('schema_invalid',path+'数量超出范围')
        if 'items' in schema:
            for index,item in enumerate(value):schema_check(item,schema['items'],path+'['+str(index)+']')
    if isinstance(value,str):
        if len(value)<schema.get('minLength',0) or len(value)>schema.get('maxLength',1000000):raise ProtocolError('schema_invalid',path+'字符串长度无效')
        if schema.get('minLength',0)>0 and not value.strip():raise ProtocolError('schema_invalid',path+'不能为空白')
    if type(value) is int and value<schema.get('minimum',-10**18):raise ProtocolError('schema_invalid',path+'低于最小值')


TEXT={'type':'string','minLength':1,'maxLength':2000}
NULL_TEXT={'type':['string','null'],'maxLength':2000}
SCOPE={'type':['object','null'],'properties':{k:NULL_TEXT for k in ('project_id','section_id','round_id')},
       'required':['project_id','section_id','round_id'],'additionalProperties':False}
REFERENCE={'type':'object','properties':{'ref_id':TEXT,'kind':{'type':'string','enum':['file','material','task','result']},
    'path':TEXT,'id':TEXT,'revision':{'type':'integer','minimum':1},'sha256':TEXT},'required':['ref_id','kind'],'additionalProperties':False}
REQUEST_SCHEMA={'type':'object','properties':{
    'protocol_version':{'type':'integer','enum':[1]},'request_id':TEXT,'task_id':NULL_TEXT,'agent_id':TEXT,'operation':TEXT,
    'scope':SCOPE,'input_snapshot_id':NULL_TEXT,'config_id':NULL_TEXT,'input_refs':{'type':'array','maxItems':200,'items':REFERENCE},
    'expected_revision':{'type':['integer','null'],'minimum':0},'payload':{'type':'object'}},
    'required':['protocol_version','request_id','agent_id','operation','input_refs','payload'],'additionalProperties':False}

RESPONSE_SCHEMA={'type':'object','properties':{
    'protocol_version':{'type':'integer','enum':[1]},'request_id':NULL_TEXT,'task_id':NULL_TEXT,'agent_id':NULL_TEXT,'operation':NULL_TEXT,
    'status':{'type':'string','enum':['completed','blocked','awaiting_review','failed','not_supported','in_progress','indeterminate']},
    'result_type':NULL_TEXT,'result_schema_version':{'type':['integer','null'],'minimum':1},'result_ref':NULL_TEXT,'coverage_ref':NULL_TEXT,
    'issue_refs':{'type':'array','items':TEXT},'provenance_ref':NULL_TEXT,
    'error':{'type':['object','null'],'properties':{'code':TEXT,'message':{'type':'string','maxLength':16000}},'required':['code','message'],'additionalProperties':False},
    'replayed':{'type':'boolean'},'model_called':{'type':'boolean'}},'additionalProperties':False}
RESPONSE_SCHEMA['required']=list(RESPONSE_SCHEMA['properties'])


def normalize_request(request):
    schema_check(request,REQUEST_SCHEMA)
    if not REQUEST_ID.fullmatch(request['request_id']):raise ProtocolError('request_id_invalid','request_id只支持1—128位字母、数字、点、下划线和连字符')
    if len(encode(request).encode('utf-8'))>2*1024*1024:raise ProtocolError('request_too_large','请求超过2MB，请使用输入引用')
    seen=set()
    for ref in request['input_refs']:
        if ref['ref_id'] in seen:raise ProtocolError('reference_invalid','input_refs引用编号重复')
        seen.add(ref['ref_id'])
        fields={'ref_id','kind','path','sha256'} if ref['kind']=='file' else {'ref_id','kind','id','revision'}
        if set(ref)-fields or ('path' if ref['kind']=='file' else 'id') not in ref:raise ProtocolError('reference_invalid','引用字段与类别不一致')
    result=dict(request)
    for key in ('task_id','scope','input_snapshot_id','config_id','expected_revision'):result.setdefault(key,None)
    return result


def response(request,status,*,result_type=None,result_ref=None,issues=None,error=None,replayed=False):
    request=request if isinstance(request,dict) else {}
    safe=lambda key:request.get(key) if isinstance(request.get(key),str) and len(request[key])<=2000 else None
    result={'protocol_version':1,'request_id':safe('request_id'),'task_id':safe('task_id'),'agent_id':safe('agent_id'),
            'operation':safe('operation'),'status':status,'result_type':result_type,'result_schema_version':1 if result_type else None,
            'result_ref':result_ref,'coverage_ref':None,'issue_refs':issues or [],'provenance_ref':None,
            'error':error,'replayed':replayed,'model_called':False}
    schema_check(result,RESPONSE_SCHEMA,'response');return result


def exit_code(result):return 0 if result['status'] in ('completed','awaiting_review') else 1 if result['status'] in ('blocked','in_progress','indeterminate') else 2
