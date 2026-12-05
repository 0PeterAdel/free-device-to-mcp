"""Origin-bound, owner-only OAuth token digests. Never persist raw tokens or grants."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time

LIFETIME=30*86400
MAX_BYTES=65536
HEX=re.compile(r'[a-f0-9]{64}')
CID=re.compile(r'[A-Za-z0-9_-]{43}')


def valid_record(cid,r):
    if not isinstance(cid,str) or not CID.fullmatch(cid) or not isinstance(r,dict):
        return False
    if set(r)!={'provider','access','access_exp','refresh','expires'}:return False
    if r['provider'] not in ('chatgpt','claude','gemini'):return False
    if not isinstance(r['access'],str) or not HEX.fullmatch(r['access']):return False
    if r['refresh'] is not None and (not isinstance(r['refresh'],str) or not HEX.fullmatch(r['refresh'])):return False
    if any(type(r[k]) is not int for k in ('access_exp','expires')):return False
    return 0<r['access_exp']<=r['expires'] and r['access_exp']<=int(time.time())+1800 and r['expires']<=int(time.time())+LIFETIME


class OAuthSessions:
    def __init__(self,origin,root=None):
        if os.name!='posix':raise ValueError('Private POSIX storage required')
        self.origin=origin
        root=Path(root) if root is not None else Path.home()/'.config/free-device-to-mcp/oauth-sessions'
        root.mkdir(mode=0o700,parents=True,exist_ok=True)
        info=root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
            raise ValueError('OAuth session directory must be owner-only')
        self.path=root/(hashlib.sha256(origin.encode()).hexdigest()+'.json')
        self.records={}
        try:fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        except FileNotFoundError:return
        with os.fdopen(fd,'rb') as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
                raise ValueError('OAuth session file must be owner-only')
            raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError('OAuth session file too large')
        data=json.loads(raw)
        if not isinstance(data,dict) or set(data)!={'origin','records'} or data['origin']!=origin:
            raise ValueError('OAuth session origin mismatch')
        records=data['records']
        if not isinstance(records,dict) or len(records)>3 or not all(valid_record(k,v) for k,v in records.items()):
            raise ValueError('Invalid OAuth session records')
        if len({r['provider'] for r in records.values()})!=len(records):
            raise ValueError('Duplicate provider sessions')
        self.records={k:r for k,r in records.items() if r['expires']>time.time()}

    def replace(self,cid,record=None):
        """Atomic replacement before issuing new credentials or acknowledging revocation."""
        updated={k:r for k,r in self.records.items() if r['expires']>time.time() and k!=cid}
        if record is not None:
            if not valid_record(cid,record):raise ValueError('Invalid OAuth session')
            updated={k:r for k,r in updated.items() if r['provider']!=record['provider']}
            updated[cid]=record
        raw=json.dumps({'origin':self.origin,'records':updated},sort_keys=True).encode()
        fd,tmp=tempfile.mkstemp(prefix='.session-',dir=self.path.parent)
        try:
            with os.fdopen(fd,'wb') as f:
                f.write(raw);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        self.records=updated
