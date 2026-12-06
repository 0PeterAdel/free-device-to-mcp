"""Private stable-origin OAuth registration storage, never bearer credentials."""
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

MAX_BYTES = 65536


def redirect_provider(uri):
    """Identify the provider only from a documented, exact OAuth callback."""
    if not isinstance(uri, str):
        return None
    if uri == 'https://chatgpt.com/connector_platform_oauth_redirect' or re.fullmatch(r'https://chatgpt\.com/connector/oauth/[A-Za-z0-9_-]{1,160}', uri):
        return 'chatgpt'
    if uri == 'https://claude.ai/api/mcp/auth_callback':
        return 'claude'
    if re.fullmatch(r'https://oauth-redirect(?:-sandbox|-test)?\.googleusercontent\.com/[ra]/[A-Za-z0-9_-]{1,240}', uri):
        return 'gemini'
    return None


def allowed_redirect(uri):
    return redirect_provider(uri) is not None


def _valid_record(cid, record):
    if not isinstance(cid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', cid):
        return False
    if not isinstance(record, dict) or set(record) != {'redirect_uris','method','secret','grants'}:
        return False
    method, secret, uris, grants = (record[k] for k in ('method','secret','redirect_uris','grants'))
    if method not in ('none','client_secret_post','client_secret_basic'):
        return False
    if method == 'none':
        if secret is not None:
            return False
    elif not isinstance(secret,str) or not re.fullmatch(r'[a-f0-9]{64}',secret):
        return False
    if not isinstance(uris,list) or not 1 <= len(uris) <= 6 or not all(
        allowed_redirect(uri)
        for uri in uris):
        return False
    providers={redirect_provider(uri) for uri in uris}
    if len(providers)!=1 or (providers!={'gemini'} and len(uris)>4): return False
    return (len(set(uris))==len(uris) and isinstance(grants,list) and
            all(isinstance(g,str) for g in grants) and 'authorization_code' in grants and
            set(grants)<= {'authorization_code','refresh_token'} and len(set(grants))==len(grants))


class ClientRegistry:
    """Only records that completed code exchange are retained."""
    def __init__(self, origin, root=None):
        if not wp.supported():raise ValueError('Private storage unavailable')
        self.win=os.name=='nt';self.lease=None
        self.origin=origin
        if self.win:
            root=wp.directory(Path(root)) if root is not None else wp.default_root('oauth-clients')
        else:
            root=Path(root) if root is not None else Path.home()/'.config/free-device-to-mcp/oauth-clients'
            root.mkdir(mode=0o700,parents=True,exist_ok=True)
            info=root.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
                raise ValueError('OAuth storage directory must be owner-only')
        self.path=root/(hashlib.sha256(origin.encode()).hexdigest()+'.json')
        self.clients={}
        if self.win:self.lease=wp.Lease(root,self.path.stem+'.lock')
        try:self._load()
        except BaseException:
            self.close();raise

    def close(self):
        if self.lease is not None:self.lease.close();self.lease=None

    def _load(self):
        if self.win:
            wp.cleanup(self.path.parent)
            try:raw=wp.read(self.path,'oauth-clients',MAX_BYTES)
            except FileNotFoundError:return
        else:
            try:fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            except FileNotFoundError:return
            with os.fdopen(fd,'rb') as handle:
                info=os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
                    raise ValueError('OAuth registration file must be owner-only')
                raw=handle.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError('OAuth registration file too large')
        data=json.loads(raw)
        if not isinstance(data,dict) or set(data)!={'origin','clients'} or data['origin']!=self.origin:
            raise ValueError('OAuth registry origin mismatch')
        clients=data['clients']
        if not isinstance(clients,dict) or len(clients)>16 or not all(_valid_record(k,v) for k,v in clients.items()):
            raise ValueError('Invalid OAuth client records')
        self.clients=clients

    def remember(self,cid,record):
        if not _valid_record(cid,record):
            raise ValueError('Invalid client registration')
        updated=dict(self.clients)
        updated[cid]=record
        if len(updated)>16:
            raise ValueError('OAuth registry limit reached')
        raw=json.dumps({'origin':self.origin,'clients':updated},sort_keys=True).encode()
        if len(raw)>MAX_BYTES:
            raise ValueError('OAuth registry too large')
        if self.win:
            if self.lease is None:raise ValueError('Registry closed')
            wp.write(self.path,'oauth-clients',raw,MAX_BYTES)
            self.clients=updated;return
        fd,tmp=tempfile.mkstemp(prefix='.registry-',dir=self.path.parent)
        try:
            with os.fdopen(fd,'wb') as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp,self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        self.clients=updated
