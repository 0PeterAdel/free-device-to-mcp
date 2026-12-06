"""Origin-bound, owner-only OAuth digests and explicit startup access preferences."""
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

_AUTO_EXPIRY=object()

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
        if not wp.supported():raise ValueError('Private storage unavailable')
        self.win=os.name=='nt';self.lease=None
        self.origin=origin
        if self.win:
            root=wp.directory(Path(root)) if root is not None else wp.default_root('oauth-sessions')
        else:
            root=Path(root) if root is not None else Path.home()/'.config/free-device-to-mcp/oauth-sessions'
            root.mkdir(mode=0o700,parents=True,exist_ok=True)
            info=root.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
                raise ValueError('OAuth session directory must be owner-only')
        self.path=root/(hashlib.sha256(origin.encode()).hexdigest()+'.json')
        self.records={}
        self.startup_access=None
        if self.win:self.lease=wp.Lease(root)
        try:self._load()
        except BaseException:
            self.close();raise

    def close(self):
        if self.lease is not None:self.lease.close();self.lease=None

    def _load(self):
        if self.win:
            wp.cleanup(self.path.parent)
            try:raw=wp.read(self.path,'oauth-sessions',MAX_BYTES)
            except FileNotFoundError:return
        else:
            try:fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            except FileNotFoundError:return
            with os.fdopen(fd,'rb') as f:
                info=os.fstat(f.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
                    raise ValueError('OAuth session file must be owner-only')
                raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError('OAuth session file too large')
        data=json.loads(raw)
        if not isinstance(data,dict) or set(data) not in ({'origin','records'},{'origin','records','startup_access'}) or data['origin']!=self.origin:
            raise ValueError('OAuth session origin mismatch')
        records=data['records']
        if not isinstance(records,dict) or len(records)>3 or not all(valid_record(k,v) for k,v in records.items()):
            raise ValueError('Invalid OAuth session records')
        if len({r['provider'] for r in records.values()})!=len(records):
            raise ValueError('Duplicate provider sessions')
        self.records={k:r for k,r in records.items() if r['expires']>time.time()}
        policy=data.get('startup_access')
        if policy is not None:
            if not isinstance(policy,dict) or set(policy) not in ({'clients','minutes'},{'clients','minutes','expires_at'}):raise ValueError('Invalid startup access policy')
            clients=policy['clients'];minutes=policy['minutes']
            if not isinstance(clients,list) or not 1<=len(clients)<=3 or not all(isinstance(x,str) and CID.fullmatch(x) for x in clients) or len(set(clients))!=len(clients) or (minutes is not None and (type(minutes) is not int or not 1<=minutes<=1440)):
                raise ValueError('Invalid startup access policy')
            # Old finite-duration preferences have no recoverable original deadline.
            # Never renew them silently; old explicitly unlimited preferences remain valid.
            if 'expires_at' not in policy:
                if minutes is not None:return
                policy={**policy,'expires_at':None}
            expiry=policy['expires_at']
            if expiry is not None and (type(expiry) is not int or expiry<=0 or expiry>int(time.time())+1440*60):raise ValueError('Invalid access deadline')
            if expiry is None and minutes is not None:raise ValueError('Timed access requires a deadline')
            if set(clients)==set(self.records) and (expiry is None or expiry>time.time()):self.startup_access=policy

    def replace(self,cid,record=None,*,clear_startup=False):
        """Atomic replacement before issuing new credentials or acknowledging revocation."""
        updated={k:r for k,r in self.records.items() if r['expires']>time.time() and k!=cid}
        if record is not None:
            if not valid_record(cid,record):raise ValueError('Invalid OAuth session')
            updated={k:r for k,r in updated.items() if r['provider']!=record['provider']}
            updated[cid]=record
        policy=self.startup_access
        if clear_startup or (policy is not None and set(policy['clients'])!=set(updated)):policy=None
        self._write(updated,policy)

    def set_startup_access(self,clients,minutes=None,expires_at=_AUTO_EXPIRY):
        """Save only explicit local opt-in for the exact remembered client set."""
        updated={k:r for k,r in self.records.items() if r['expires']>time.time()}
        if clients is None:
            policy=None
        else:
            if not clients or set(clients)!=set(updated) or (minutes is not None and (type(minutes) is not int or not 1<=minutes<=1440)):
                raise ValueError('Remember all linked providers before enabling startup access')
            if expires_at is _AUTO_EXPIRY:expires_at=None if minutes is None else int(time.time())+minutes*60
            if expires_at is not None and (type(expires_at) is not int or not time.time()<expires_at<=int(time.time())+1440*60):raise ValueError('Invalid access deadline')
            if minutes is not None and (expires_at is None or expires_at>int(time.time())+minutes*60):raise ValueError('Timed access cannot be extended')
            policy={'clients':sorted(clients),'minutes':minutes,'expires_at':expires_at}
        self._write(updated,policy)

    def _write(self,updated,policy):
        raw=json.dumps({'origin':self.origin,'records':updated,'startup_access':policy},sort_keys=True).encode()
        if self.win:
            if self.lease is None:raise ValueError('Invalid Windows session store state')
            wp.write(self.path,'oauth-sessions',raw,MAX_BYTES)
            self.records=updated;self.startup_access=policy;return
        fd,tmp=tempfile.mkstemp(prefix='.session-',dir=self.path.parent)
        try:
            with os.fdopen(fd,'wb') as f:
                f.write(raw);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        self.records=updated
        self.startup_access=policy
