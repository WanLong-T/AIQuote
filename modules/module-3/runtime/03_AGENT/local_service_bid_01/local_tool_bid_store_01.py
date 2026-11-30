"""A01独立SQLite快照存储；未指定数据库时不创建业务数据。"""
from contextlib import contextmanager
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3


def now():return datetime.now(timezone.utc).isoformat()
def encode(data):return json.dumps(data,ensure_ascii=False,sort_keys=True,allow_nan=False)
def digest(data):return hashlib.sha256(encode(data).encode('utf-8')).hexdigest()
def read_json(path):
    path=Path(path)
    if path.stat().st_size>2*1024*1024:raise ValueError('配置JSON超过2MB')
    return json.loads(path.read_text(encoding='utf-8-sig'))
def required(data,key):
    value=data.get(key)
    if not isinstance(value,str) or not value.strip() or len(value)>2000:raise ValueError(key+'须为1—2000字符的非空字符串')
    return value
def strings(value,label):
    if not isinstance(value,list) or len(value)>200 or any(not isinstance(v,str) or not v.strip() or len(v)>2000 for v in value) or len(set(value))!=len(value):raise ValueError(label+'须为不重复的字符串数组')
    return value
def revision(value):
    if type(value) is not int or value<1:raise ValueError('版本须为正整数')
    return value


class BidStore:
    def __init__(self,database):
        self.path=Path(database).resolve()
        self.file_root=self.path.parent/'local_data_bid_files_01'

    @contextmanager
    def connect(self,write=False):
        if write:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            db=sqlite3.connect(self.path,timeout=10)
        else:
            if not self.path.is_file():raise ValueError('A01资料任务库尚未建立')
            db=sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,timeout=10)
        try:
            if write:
                db.execute('CREATE TABLE IF NOT EXISTS bid_snapshots (kind TEXT NOT NULL,id TEXT NOT NULL,revision INTEGER NOT NULL,payload TEXT NOT NULL,sha256 TEXT NOT NULL,saved_at TEXT NOT NULL,PRIMARY KEY(kind,id,revision))')
            with db:yield db
        finally:db.close()

    def _load(self,db,kind,identity,version=None):
        if kind not in ('material','task'):raise ValueError('快照类别无效')
        query='SELECT revision,payload,sha256,saved_at FROM bid_snapshots WHERE kind=? AND id=?';args=(kind,identity)
        if version is not None:revision(version);query+=' AND revision=?';args+=(version,)
        row=db.execute(query+' ORDER BY revision DESC LIMIT 1',args).fetchone()
        if row is None:raise ValueError('资料/任务或指定版本不存在')
        data=json.loads(row[1])
        if digest(data)!=row[2]:raise ValueError('快照内容指纹不一致')
        return {'id':identity,'revision':row[0],'data':data,'sha256':row[2],'saved_at':row[3]}

    def load(self,kind,identity,version=None):
        with self.connect() as db:return self._load(db,kind,identity,version)

    def append(self,db,kind,identity,data,expected_revision):
        if type(expected_revision) is not int or expected_revision<0:raise ValueError('预期版本须为非负整数')
        current=db.execute('SELECT MAX(revision) FROM bid_snapshots WHERE kind=? AND id=?',(kind,identity)).fetchone()[0] or 0
        if current!=expected_revision:raise ValueError('版本已变化，请重新查询；未覆盖已有快照')
        value=expected_revision+1
        db.execute('INSERT INTO bid_snapshots VALUES (?,?,?,?,?,?)',(kind,identity,value,encode(data),digest(data),now()))
        return self._load(db,kind,identity,value)

    def listing(self,kind):
        if not self.path.exists():return []
        with self.connect() as db:
            rows=db.execute('SELECT id,MAX(revision) FROM bid_snapshots WHERE kind=? GROUP BY id ORDER BY id',(kind,)).fetchall()
            return [self._load(db,kind,row[0],row[1]) for row in rows]

    def history(self,kind,identity):
        with self.connect() as db:
            self._load(db,kind,identity)
            return [{'revision':r[0],'saved_at':r[1],'sha256':r[2]} for r in db.execute('SELECT revision,saved_at,sha256 FROM bid_snapshots WHERE kind=? AND id=? ORDER BY revision',(kind,identity))]
