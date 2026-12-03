"""A01资料登记、版本与明确适用范围；不解析正文、不调用模型。"""
from copy import deepcopy
import hashlib
from pathlib import Path
import os
import json
import tempfile
from uuid import uuid4
from local_tool_bid_store_01 import required,strings,revision

PURPOSES=('tender','addendum','enterprise_proof','bid_document','public_result','other')
MAX_BYTES=256*1024*1024


def file_hash(path):
    path=Path(path);size=0;sha=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            size+=len(block)
            if size>MAX_BYTES:raise ValueError('单份登记文件超过256MB，请拆分或另行配置支持范围')
            sha.update(block)
    return sha.hexdigest(),size


def validate_metadata(metadata):
    if not isinstance(metadata,dict) or set(metadata)-{'name','purpose','source_version','scope','subject','relations','note'}:raise ValueError('资料元数据包含未知字段')
    data=deepcopy(metadata)
    for key in ('name','source_version'):required(data,key)
    if data.get('purpose') not in PURPOSES:raise ValueError('资料用途无效')
    scope=data.get('scope')
    if not isinstance(scope,dict) or set(scope)-{'status','kind','project_id','section_ids','round_id'}:raise ValueError('资料范围结构无效')
    if scope.get('status') not in ('pending','confirmed') or scope.get('kind') not in ('case','enterprise','unknown'):raise ValueError('须明确范围类别和确认状态')
    for key in ('project_id','round_id'):
        if scope.get(key) is not None:required(scope,key)
    strings(scope.get('section_ids',[]),'section_ids')
    scope.setdefault('section_ids',[]);scope.setdefault('project_id',None);scope.setdefault('round_id',None)
    if scope['status']=='confirmed':
        if scope['kind']=='case':
            required(scope,'project_id');required(scope,'round_id')
            if not scope['section_ids']:raise ValueError('确认项目范围时必须明确适用标段')
        elif scope['kind']=='enterprise':
            if data['purpose']!='enterprise_proof':raise ValueError('只有企业证明可以声明企业通用范围')
            required(data,'subject')
            if scope['project_id'] or scope['section_ids'] or scope['round_id']:raise ValueError('企业通用范围不混填项目标段')
        else:raise ValueError('未知范围不能标为已确认')
    for key in ('subject','note'):
        if data.get(key) is not None and (not isinstance(data[key],str) or len(data[key])>4000):raise ValueError(key+'格式无效')
    relations=data.setdefault('relations',[])
    if not isinstance(relations,list) or len(relations)>100:raise ValueError('资料关系须为不超过100项的数组')
    seen=set()
    for relation in relations:
        if not isinstance(relation,dict) or set(relation)-{'kind','document_id','revision','note'}:raise ValueError('资料关系格式无效')
        if relation.get('kind') not in ('supplements','replaces'):raise ValueError('仅登记补充或整份文件替换关系')
        required(relation,'document_id');revision(relation.get('revision'))
        identity=(relation['kind'],relation['document_id'],relation['revision'])
        if identity in seen:raise ValueError('资料关系重复')
        seen.add(identity)
    return data


def check_relations(store,db,identity,data,version):
    for relation in data['relations']:
        if relation['document_id']==identity:raise ValueError('本文件修订请使用版本记录，不自引用为补遗关系')
        target=store._load(db,'material',relation['document_id'],relation['revision'])['data']
        left,right=data['scope'],target['scope']
        if left['status']=='confirmed' and right['status']=='confirmed':
            if left['kind']!=right['kind']:raise ValueError('资料关系适用范围类别不一致')
            if left['kind']=='case' and (left['project_id']!=right['project_id'] or left['round_id']!=right['round_id'] or not set(left['section_ids'])&set(right['section_ids'])):raise ValueError('资料关系跨项目、轮次或不相交标段')


def stage_file(store,source):
    source=Path(source).resolve()
    if not source.is_file():raise ValueError('待登记文件不存在')
    store.file_root.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='import-',dir=store.file_root)
    temporary=Path(name)
    try:
        total=0;sha=hashlib.sha256()
        with os.fdopen(fd,'wb') as target,source.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''):
                total+=len(block)
                if total>MAX_BYTES:raise ValueError('单份登记文件超过256MB')
                target.write(block);sha.update(block)
        if total==0:raise ValueError('空文件不能登记为有效输入')
        key=sha.hexdigest();destination=store.file_root/key
        if destination.exists():
            if file_hash(destination)!=(key,total):raise ValueError('已存文件内容损坏，未覆盖')
            temporary.unlink();created=False
        else:temporary.rename(destination);created=True
        return {'sha256':key,'bytes':total,'blob':key,'suffix':source.suffix.lower(),'original_name':source.name,'imported_from':str(source)},created
    finally:
        if temporary.exists():temporary.unlink()


def material_path(store,data):
    blob=data['file']['blob']
    if not isinstance(blob,str) or len(blob)!=64 or any(c not in '0123456789abcdef' for c in blob):raise ValueError('文件存储标识无效')
    path=(store.file_root/blob).resolve()
    if path.parent!=store.file_root.resolve():raise ValueError('文件路径越界')
    return path


def inspect_file(store,data):
    try:
        key,size=file_hash(material_path(store,data))
        return {'intact':key==data['file']['sha256'] and size==data['file']['bytes']}
    except (OSError,ValueError) as exc:return {'intact':False,'reason':str(exc)}


def save_material(store,metadata,source=None,identity=None,expected_revision=0):
    clean=validate_metadata(metadata);identity=identity or 'DOC-'+uuid4().hex
    if type(expected_revision) is not int or expected_revision<0:raise ValueError('预期版本须为非负整数')
    if source is None and expected_revision==0:raise ValueError('首次登记必须提供文件')
    record=None;created=False
    try:
        with store.connect(write=True) as db:
            db.execute('BEGIN IMMEDIATE')
            old=store._load(db,'material',identity) if expected_revision else None
            if old and old['revision']!=expected_revision:raise ValueError('资料版本已变化')
            if old:
                old_scope,new_scope=old['data']['scope'],clean['scope']
                for key in ('project_id','round_id'):
                    if old_scope.get(key) and new_scope.get(key)!=old_scope[key]:raise ValueError('已有确定归属不能移到其他项目或轮次，请新建资料记录')
                if old_scope['status']=='confirmed' and (new_scope['kind']!=old_scope['kind'] or set(new_scope['section_ids'])!=set(old_scope['section_ids'])):raise ValueError('已确认资料适用标段变更须新建资料记录')
            check_relations(store,db,identity,clean,expected_revision+1)
            if source is not None:record,created=stage_file(store,source)
            else:
                record=deepcopy(old['data']['file'])
                if not inspect_file(store,old['data'])['intact']:raise ValueError('已存文件缺失或损坏')
            if old and record['sha256']!=old['data']['file']['sha256'] and clean['source_version']==old['data']['source_version']:raise ValueError('文件内容变化时必须明确新的来源版本标签')
            data={**clean,'document_id':identity,'file':record,'parse_status':'not_parsed','parse_coverage':None}
            saved=store.append(db,'material',identity,data,expected_revision)
        return saved
    except Exception:
        if created and record:
            # 仅清理本次失败事务刚创建、尚未被引用的内容文件。
            path=material_path(store,{'file':record})
            with store.connect(write=True) as db:
                db.execute('BEGIN IMMEDIATE')
                referenced=any(json.loads(row[0]).get('file',{}).get('blob')==record['blob'] for row in db.execute("SELECT payload FROM bid_snapshots WHERE kind='material'"))
                if not referenced and path.is_file():path.unlink()
        raise
