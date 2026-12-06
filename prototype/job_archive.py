"""Opt-in private job result archive. No credentials, command replay or remote writes.

The caller must obtain local consent and pass the verified OAuth client ID.
Records are scoped to the exact resource and client. A private directory and
exclusive lock prevent concurrent bridge instances from rewriting the archive.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
try:
    from . import windows_private as wp
except ImportError:
    import windows_private as wp
import time

MAX_RECORDS=128
MAX_RECORD_BYTES=1024*1024
MAX_OUTPUT_CHARS=65536
RETENTION_SECONDS=7*86400
ACTIVE={'awaiting approval','queued','running','cancelling'}
TERMINAL={'success','failed','cancelled','timed_out','rejected','expired','interrupted'}
ID=re.compile(r'[a-f0-9]{24}')
CLIENT=re.compile(r'[A-Za-z0-9_-]{1,128}')
FIELDS={'id','workspace_id','request_id','status','created','updated','owner','stdout','stderr','exit_code','duration_ms','truncated','output_incomplete','timed_out'}


def _owner(client_id):
    if not isinstance(client_id,str) or not CLIENT.fullmatch(client_id):
        raise ValueError('Verified client identity required')
    return hashlib.sha256(client_id.encode()).hexdigest()


def _private(info,kind):
    return kind(info.st_mode) and info.st_uid==os.getuid() and not stat.S_IMODE(info.st_mode)&0o077


def _id(value):
    return isinstance(value,str) and ID.fullmatch(value) is not None


def _record_valid(record):
    if not isinstance(record,dict) or set(record)!=FIELDS: return False
    if not _id(record['id']) or not (record['workspace_id']=='default' or _id(record['workspace_id'])): return False
    rid=record['request_id']
    if rid is not None and (not isinstance(rid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,64}',rid)): return False
    if not isinstance(record['status'],str) or record['status'] not in ACTIVE|TERMINAL: return False
    if not isinstance(record['owner'],str) or not re.fullmatch(r'[a-f0-9]{64}',record['owner']): return False
    if any(type(record[k]) is not int or record[k]<0 for k in ('created','updated')): return False
    if any(not isinstance(record[k],str) or len(record[k])>MAX_OUTPUT_CHARS for k in ('stdout','stderr')): return False
    if any(record[k] is not None and type(record[k]) is not int for k in ('exit_code','duration_ms')): return False
    return all(type(record[k]) is bool for k in ('truncated','output_incomplete','timed_out'))


class JobArchive:
    """Local-only opt-in archive, with bounded retention and no replay API."""
    def __init__(self,resource,root=None,clock=None):
        if not wp.supported():raise ValueError('Private storage unavailable')
        self.win=os.name=='nt'
        if not isinstance(resource,str) or not resource.startswith('https://') or not resource.endswith('/mcp'):
            raise ValueError('Exact HTTPS MCP resource required')
        self.clock=clock or time.time
        self.records={}
        self.lock=None
        if self.win:
            base=wp.directory(Path(root)) if root is not None else wp.default_root('job-history')
            self.root=wp.directory(base/hashlib.sha256(resource.encode()).hexdigest())
            self.resource=resource
            self.lock=wp.Lease(self.root)
            try:self._load()
            except BaseException:self.close();raise
            return
        import fcntl
        base=Path(root) if root is not None else Path.home()/'.config/free-device-to-mcp/job-history'
        base.mkdir(mode=0o700,parents=True,exist_ok=True)
        if not _private(base.lstat(),stat.S_ISDIR):
            raise ValueError('Archive root must be owner-only')
        self.root=base/hashlib.sha256(resource.encode()).hexdigest()
        self.root.mkdir(mode=0o700,exist_ok=True)
        if not _private(self.root.lstat(),stat.S_ISDIR):
            raise ValueError('Archive directory must be owner-only')
        self.resource=resource
        fd=os.open(self.root/'.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            if not _private(os.fstat(fd),stat.S_ISREG): raise ValueError('Archive lock must be owner-only')
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.lock=fd
            self._load()
        except BaseException:
            os.close(fd); self.lock=None; raise

    @classmethod
    def open_if_enabled(cls,resource,root=None,clock=None):
        if not wp.supported():return None
        if os.name=='nt':
            base=Path(root) if root is not None else wp.default_root('job-history')
            folder=base/hashlib.sha256(resource.encode()).hexdigest()
            try:
                wp.check(base,True);wp.check(folder,True)
                marker=wp.read(folder/'.enabled','job-history:'+resource,16)
            except FileNotFoundError:return None
            if marker!=b'enabled\n':raise ValueError('Invalid local history preference')
            return cls(resource,root,clock)
        base=Path(root) if root is not None else Path.home()/'.config/free-device-to-mcp/job-history'
        folder=base/hashlib.sha256(resource.encode()).hexdigest()
        try:
            for path in (base,folder):
                if not _private(path.lstat(),stat.S_ISDIR): raise ValueError('Archive directory must be owner-only')
            fd=os.open(folder/'.enabled',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        except FileNotFoundError: return None
        with os.fdopen(fd,'rb') as marker:
            if not _private(os.fstat(marker.fileno()),stat.S_ISREG) or marker.read(16)!=b'enabled\n':
                raise ValueError('Invalid local history preference')
        return cls(resource,root,clock)

    def enable(self):
        self._check_open()
        if self.win:
            wp.write(self.root/'.enabled','job-history:'+self.resource,b'enabled\n',16,exclusive=True);return
        fd=os.open(self.root/'.enabled',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as marker:
            marker.write(b'enabled\n');marker.flush();os.fsync(marker.fileno())

    def disable(self):
        self._check_open()
        # Disable retrieval first; deletion errors must be reported locally.
        if self.win and (self.root/'.enabled').exists():wp.check(self.root/'.enabled')
        (self.root/'.enabled').unlink(missing_ok=True)
        self.purge()

    def find_request(self,client_id,workspace_id,request_id):
        owner=_owner(client_id);self.prune()
        for r in self.records.values():
            if r['owner']==owner and r['workspace_id']==workspace_id and r['request_id']==request_id:
                return r['id']
        return None

    def __enter__(self): return self
    def __exit__(self,*_): self.close()
    def close(self):
        if self.lock is not None:
            if self.win:self.lock.close()
            else:os.close(self.lock)
            self.lock=None

    def _check_open(self):
        if self.lock is None: raise ValueError('Archive is closed')

    def _cleanup_temps(self):
        if self.win:
            wp.cleanup(self.root);return
        # Only our own abandoned atomic-write files, while holding the archive lock.
        for path in self.root.glob('.job-*'):
            if not re.fullmatch(r'\.job-[A-Za-z0-9_-]+',path.name) or not _private(path.lstat(),stat.S_ISREG):
                raise ValueError('Unsafe archive temporary file')
            path.unlink()

    def _load(self):
        self._cleanup_temps()
        paths=list(self.root.glob('*.json'))
        if len(paths)>MAX_RECORDS: raise ValueError('Archive record limit exceeded')
        for path in paths:
            if not _id(path.stem): raise ValueError('Invalid archive record name')
            if self.win:raw=wp.read(path,'job-history:'+self.resource,MAX_RECORD_BYTES)
            else:
                fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                with os.fdopen(fd,'rb') as handle:
                    if not _private(os.fstat(handle.fileno()),stat.S_ISREG): raise ValueError('Archive record must be owner-only')
                    raw=handle.read(MAX_RECORD_BYTES+1)
            if len(raw)>MAX_RECORD_BYTES: raise ValueError('Archive record too large')
            envelope=json.loads(raw)
            if not isinstance(envelope,dict) or set(envelope)!={'resource','record'} or envelope['resource']!=self.resource:
                raise ValueError('Archive resource mismatch')
            record=envelope['record']
            if not _record_valid(record) or record['id']!=path.stem: raise ValueError('Invalid archived record')
            self.records[record['id']]=record
        self.prune()
        # An interrupted prior process is never assumed successful or requeued.
        for record in list(self.records.values()):
            if record['status'] in ACTIVE:
                updated=dict(record,status='interrupted',output_incomplete=True)
                self._write(updated)
                self.records[record['id']]=updated
        self.prune()

    def _write(self,record):
        self._check_open()
        raw=json.dumps({'resource':self.resource,'record':record},ensure_ascii=False,separators=(',',':')).encode('utf-8')
        if len(raw)>MAX_RECORD_BYTES: raise ValueError('Archive record too large')
        if self.win:
            wp.write(self.root/(record['id']+'.json'),'job-history:'+self.resource,raw,MAX_RECORD_BYTES);return
        fd,tmp=tempfile.mkstemp(prefix='.job-',dir=self.root)
        try:
            with os.fdopen(fd,'wb') as handle:
                handle.write(raw);handle.flush();os.fsync(handle.fileno())
            os.replace(tmp,self.root/(record['id']+'.json'))
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    def _delete(self,jid):
        target=self.root/(jid+'.json')
        if self.win and (target.exists() or target.is_symlink()):wp.check(target)
        target.unlink(missing_ok=True)
        self.records.pop(jid,None)

    def prune(self):
        self._check_open()
        now=int(self.clock())
        for jid,record in list(self.records.items()):
            if record['status'] not in ACTIVE and now-record['updated']>=RETENTION_SECONDS: self._delete(jid)

    def save(self,client_id,job):
        """Snapshot only a whitelisted result; never command arguments or grants.

        Call before launch for an interrupted-job marker and on final completion.
        The caller serializes archive access. A write error must be surfaced.
        """
        self._check_open()
        self.prune()
        owner=_owner(client_id)
        jid=job.get('id')
        if not _id(jid): raise ValueError('Invalid job ID')
        old=self.records.get(jid)
        if old and old['owner']!=owner: raise ValueError('Archive owner mismatch')
        if old and old['status'] in TERMINAL: raise ValueError('Final archived results are immutable')
        now=int(self.clock())
        stdout=job.get('stdout','');stderr=job.get('stderr','')
        if not isinstance(stdout,str) or not isinstance(stderr,str): raise ValueError('Invalid output')
        rec={'id':jid,'workspace_id':job.get('workspace_id','default'),'request_id':job.get('request_id'),
             'status':job['status'],'created':old['created'] if old else now,'updated':now,'owner':owner,
             'stdout':stdout[:MAX_OUTPUT_CHARS],'stderr':stderr[:MAX_OUTPUT_CHARS],
             'exit_code':job.get('exit_code'),'duration_ms':job.get('duration_ms'),
             'truncated':bool(job.get('truncated')) or len(stdout)>MAX_OUTPUT_CHARS or len(stderr)>MAX_OUTPUT_CHARS,
             'output_incomplete':bool(job.get('output_incomplete')),'timed_out':bool(job.get('timed_out'))}
        if not _record_valid(rec): raise ValueError('Invalid job snapshot')
        if old is None and len(self.records)>=MAX_RECORDS:
            completed=[r for r in self.records.values() if r['status'] not in ACTIVE]
            if not completed: raise ValueError('Archive full of active jobs')
            victim=min(completed,key=lambda r:(r['updated'],r['id']))
            self._delete(victim['id'])
        self._write(rec)
        self.records[jid]=rec

    def list(self,client_id,offset=0,request_id=None,workspace_id=None):
        owner=_owner(client_id);self.prune()
        if request_id is not None and (not isinstance(request_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,64}',request_id)):raise ValueError('Invalid request_id')
        if workspace_id is not None and not (workspace_id=='default' or _id(workspace_id)):raise ValueError('Invalid history workspace ID')
        if type(offset) is not int or not 0<=offset<=MAX_RECORDS: raise ValueError('Invalid history offset')
        rows=sorted((r for r in self.records.values() if r['owner']==owner and (request_id is None or r['request_id']==request_id) and (workspace_id is None or r['workspace_id']==workspace_id)),key=lambda r:(r['updated'],r['id']),reverse=True)
        page=[{k:r[k] for k in ('id','workspace_id','request_id','status','created','updated','exit_code','duration_ms')} for r in rows[offset:offset+32]]
        return {'jobs':page,'next_offset':offset+len(page) if offset+len(page)<len(rows) else None,'retained':len(rows)}

    def read(self,client_id,jid,stdout_offset=0,stderr_offset=0):
        owner=_owner(client_id);self.prune()
        if any(type(o) is not int or not 0<=o<=MAX_OUTPUT_CHARS for o in (stdout_offset,stderr_offset)): raise ValueError('Invalid output offset')
        r=self.records.get(jid) if _id(jid) else None
        if not r or r['owner']!=owner: raise ValueError('Archived job unavailable')
        result={k:v for k,v in r.items() if k!='owner'}
        for field,offset in (('stdout',stdout_offset),('stderr',stderr_offset)):
            page=r[field][offset:offset+8192]
            result[field]=page;result[field+'_next_offset']=offset+len(page);result[field+'_has_more']=offset+len(page)<len(r[field]);result[field+'_available_chars']=len(r[field])
        return result

    def purge(self):
        """Local caller only; no MCP endpoint should expose this operation."""
        self._check_open()
        self._cleanup_temps()
        for jid in list(self.records): self._delete(jid)
