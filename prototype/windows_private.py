"""Current-user Windows DPAPI and private NTFS storage, using only stdlib.

Keep the FMCW1 envelope, entropy, directory layout and ACL contract compatible
with earlier pywin32 releases. No elevation, plaintext or machine-DPAPI fallback.
Same-user processes and administrators are not a security boundary.
"""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import stat
import secrets

P=c.c_void_p
DWORD=w.DWORD
HANDLE=w.HANDLE
INVALID_HANDLE=c.c_void_p(-1).value
GENERIC_READ=0x80000000
GENERIC_WRITE=0x40000000
READ_CONTROL=0x20000
OPEN_EXISTING=3
OPEN_ALWAYS=4
CREATE_NEW=1
NO_REPARSE=0x00200000
BACKUP_SEMANTICS=0x02000000
SECURITY_INFO=5
FILE_ALL_ACCESS=0x1f01ff

class Blob(c.Structure):
    _fields_=[('size',DWORD),('data',P)]

class Attributes(c.Structure):
    _fields_=[('length',DWORD),('descriptor',P),('inherit',w.BOOL)]

class FileInfo(c.Structure):
    _fields_=[('attributes',DWORD),('created',w.FILETIME),('accessed',w.FILETIME),
              ('written',w.FILETIME),('volume',DWORD),('size_high',DWORD),
              ('size_low',DWORD),('links',DWORD),('index_high',DWORD),('index_low',DWORD)]

class AclInfo(c.Structure):
    _fields_=[('count',DWORD),('used',DWORD),('free',DWORD)]

class AceHeader(c.Structure):
    _fields_=[('type',c.c_ubyte),('flags',c.c_ubyte),('size',w.WORD)]

class AllowedAce(c.Structure):
    _fields_=[('header',AceHeader),('mask',DWORD),('sid_start',DWORD)]

class Native:
    def __init__(self):
        self.kernel=c.WinDLL('kernel32',use_last_error=True)
        self.adv=c.WinDLL('advapi32',use_last_error=True)
        self.crypt=c.WinDLL('crypt32',use_last_error=True)
        def bind(lib,name,result,*args):
            fn=getattr(lib,name);fn.restype=result;fn.argtypes=list(args)
            setattr(self,name,fn)
        k,a,d=self.kernel,self.adv,self.crypt
        ptr=c.POINTER
        bind(k,'GetCurrentProcess',HANDLE)
        bind(k,'CloseHandle',w.BOOL,HANDLE)
        bind(k,'LocalFree',P,P)
        bind(k,'GetDriveTypeW',w.UINT,w.LPCWSTR)
        bind(k,'GetVolumeInformationW',w.BOOL,w.LPCWSTR,w.LPWSTR,DWORD,ptr(DWORD),ptr(DWORD),ptr(DWORD),w.LPWSTR,DWORD)
        bind(k,'CreateDirectoryW',w.BOOL,w.LPCWSTR,ptr(Attributes))
        bind(k,'CreateFileW',HANDLE,w.LPCWSTR,DWORD,DWORD,ptr(Attributes),DWORD,DWORD,HANDLE)
        bind(k,'GetFileInformationByHandle',w.BOOL,HANDLE,ptr(FileInfo))
        bind(k,'GetFileType',DWORD,HANDLE)
        bind(k,'ReadFile',w.BOOL,HANDLE,P,DWORD,ptr(DWORD),P)
        bind(k,'WriteFile',w.BOOL,HANDLE,P,DWORD,ptr(DWORD),P)
        bind(k,'FlushFileBuffers',w.BOOL,HANDLE)
        bind(a,'OpenProcessToken',w.BOOL,HANDLE,DWORD,ptr(HANDLE))
        bind(a,'GetTokenInformation',w.BOOL,HANDLE,c.c_int,P,DWORD,ptr(DWORD))
        bind(a,'ConvertSidToStringSidW',w.BOOL,P,ptr(P))
        bind(a,'ConvertStringSecurityDescriptorToSecurityDescriptorW',w.BOOL,w.LPCWSTR,DWORD,ptr(P),ptr(DWORD))
        bind(a,'GetSecurityInfo',DWORD,HANDLE,c.c_int,DWORD,ptr(P),ptr(P),ptr(P),ptr(P),ptr(P))
        bind(a,'GetAclInformation',w.BOOL,P,P,DWORD,c.c_int)
        bind(a,'GetAce',w.BOOL,P,DWORD,ptr(P))
        bind(a,'EqualSid',w.BOOL,P,P)
        bind(d,'CryptProtectData',w.BOOL,ptr(Blob),w.LPCWSTR,ptr(Blob),P,P,DWORD,ptr(Blob))
        bind(d,'CryptUnprotectData',w.BOOL,ptr(Blob),ptr(P),ptr(Blob),P,P,DWORD,ptr(Blob))

_native=None

def native():
    global _native
    if os.name!='nt':raise ValueError('Windows private storage unavailable')
    if _native is None:_native=Native()
    return _native

def available():
    if os.name!='nt':return False
    try:native();return True
    except (OSError,AttributeError):return False

def supported():
    return os.name=='posix' or available()

def require(ok,message):
    if not ok:raise ValueError(message)

@contextmanager
def user_sid():
    api=native();token=HANDLE()
    require(api.OpenProcessToken(api.GetCurrentProcess(),8,c.byref(token)),'Cannot query Windows user')
    try:
        needed=DWORD()
        api.GetTokenInformation(token,1,None,0,c.byref(needed))
        require(0<needed.value<=65536,'Invalid Windows token size')
        data=c.create_string_buffer(needed.value)
        require(api.GetTokenInformation(token,1,data,needed,c.byref(needed)),'Cannot read Windows user')
        sid=c.cast(data,c.POINTER(P))[0]
        require(sid,'Missing Windows user SID')
        yield sid
    finally:api.CloseHandle(token)

@contextmanager
def attributes(directory):
    api=native();text=P();descriptor=P()
    with user_sid() as sid:
        require(api.ConvertSidToStringSidW(sid,c.byref(text)),'Cannot encode Windows user SID')
        try:sid_string=c.wstring_at(text)
        finally:api.LocalFree(text)
    sddl='O:'+sid_string+'D:P(A;'+('OICI' if directory else '')+';FA;;;'+sid_string+')'
    require(api.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl,1,c.byref(descriptor),None),'Cannot create private Windows ACL')
    try:yield Attributes(c.sizeof(Attributes),descriptor,False)
    finally:api.LocalFree(descriptor)

def _check_chain(path):
    path=Path(os.path.abspath(path))
    if not path.drive or path.drive.startswith('\\\\'):
        raise ValueError('Private storage requires a local Windows drive')
    api=native();fs=c.create_unicode_buffer(32)
    require(api.GetDriveTypeW(path.anchor)==3 and api.GetVolumeInformationW(path.anchor,None,0,None,None,None,fs,len(fs)) and fs.value.upper()=='NTFS',
            'Private storage requires a fixed NTFS volume')
    for item in reversed((path,*path.parents)):
        info=item.lstat()
        if getattr(info,'st_file_attributes',0)&0x400 or stat.S_ISLNK(info.st_mode):
            raise ValueError('Private storage reparse points are not allowed')
    return path

def _open(path,access,share,disposition,flags,attrs=None):
    handle=native().CreateFileW(str(path),access,share,c.byref(attrs) if attrs is not None else None,disposition,flags,None)
    require(handle not in (None,INVALID_HANDLE),'Cannot open private Windows object')
    return handle

def _check_handle(handle,directory=False):
    api=native();info=FileInfo()
    require(api.GetFileType(handle)==1 and api.GetFileInformationByHandle(handle,c.byref(info)),
            'Cannot verify private Windows object')
    require(not info.attributes&0x400 and bool(info.attributes&0x10)==directory and (directory or info.links==1),
            'Invalid private Windows object')
    owner=P();acl=P();descriptor=P()
    result=api.GetSecurityInfo(handle,1,SECURITY_INFO,c.byref(owner),None,c.byref(acl),None,c.byref(descriptor))
    try:
        require(result==0 and owner and acl,'Cannot verify Windows private ACL')
        with user_sid() as sid:
            info=AclInfo()
            require(api.EqualSid(owner,sid) and api.GetAclInformation(acl,c.byref(info),c.sizeof(info),2) and info.count==1,
                    'Windows private storage must be current-user only')
            ace=P()
            require(api.GetAce(acl,0,c.byref(ace)) and ace,'Cannot verify Windows private ACE')
            entry=c.cast(ace,c.POINTER(AllowedAce)).contents
            require(entry.header.type==0 and entry.header.size>=16 and not entry.header.flags&8 and
                    entry.mask&FILE_ALL_ACCESS==FILE_ALL_ACCESS and
                    api.EqualSid(c.c_void_p(ace.value+AllowedAce.sid_start.offset),sid),
                    'Unexpected Windows private storage ACL')
    finally:
        if descriptor:api.LocalFree(descriptor)

def check(path,directory=False):
    path=_check_chain(path)
    handle=_open(path,READ_CONTROL,7,OPEN_EXISTING,NO_REPARSE|BACKUP_SEMANTICS)
    try:_check_handle(handle,directory)
    finally:native().CloseHandle(handle)
    return path

def directory(path):
    path=Path(os.path.abspath(path));_check_chain(path.parent)
    with attributes(True) as attrs:
        if not native().CreateDirectoryW(str(path),c.byref(attrs)) and c.get_last_error()!=183:
            raise ValueError('Cannot create private Windows directory')
    return check(path,True)

def default_root(purpose):
    root=os.environ.get('LOCALAPPDATA')
    if not root or not Path(root).is_absolute():raise ValueError('Windows LOCALAPPDATA unavailable')
    return directory(directory(Path(root)/'FreeMCP-private-v1')/purpose)

class Lease:
    def __init__(self,root,name='.lock'):
        self.handle=None
        path=check(root,True)/name
        try:
            if path.exists() or path.is_symlink():check(path)
            with attributes(False) as attrs:
                self.handle=_open(path,GENERIC_READ|GENERIC_WRITE|READ_CONTROL,0,OPEN_ALWAYS,NO_REPARSE|0x80,attrs)
            _check_handle(self.handle)
        except (OSError,ValueError):
            self.close();raise ValueError('Private Windows store unavailable or already open') from None
    def close(self):
        if self.handle is not None:native().CloseHandle(self.handle);self.handle=None
    def __del__(self):
        self.close()

def _entropy(purpose,name):
    return hashlib.sha256(('FreeMCP-private-v1\0'+purpose+'\0'+name).encode()).digest()

def _dpapi(raw,entropy,protect,limit):
    api=native();buf=c.create_string_buffer(raw);salt=c.create_string_buffer(entropy)
    source=Blob(len(raw),c.cast(buf,P));extra=Blob(len(entropy),c.cast(salt,P));result=Blob()
    if protect:
        ok=api.CryptProtectData(c.byref(source),'FreeMCP private state',c.byref(extra),None,None,1,c.byref(result))
    else:
        ok=api.CryptUnprotectData(c.byref(source),None,c.byref(extra),None,None,1,c.byref(result))
    try:
        require(ok,'Cannot encrypt Windows private state' if protect else 'Cannot decrypt Windows private state')
        require(result.size<=limit,'Private state exceeds size limit')
        return c.string_at(result.data,result.size)
    finally:
        if result.data:api.LocalFree(result.data)

def read(path,purpose,limit):
    path=_check_chain(path)
    handle=_open(path,GENERIC_READ|READ_CONTROL,1,OPEN_EXISTING,NO_REPARSE)
    try:
        _check_handle(handle)
        buffer=c.create_string_buffer(limit+65537);count=DWORD()
        require(native().ReadFile(handle,buffer,len(buffer),c.byref(count),None),'Cannot read private state')
        encrypted=buffer.raw[:count.value]
    finally:native().CloseHandle(handle)
    if len(encrypted)>limit+65536 or not encrypted.startswith(b'FMCW1\0'):
        raise ValueError('Invalid encrypted Windows state')
    return _dpapi(encrypted[6:],_entropy(purpose,path.name),False,limit)

def write(path,purpose,raw,limit,*,exclusive=False):
    path=Path(path);check(path.parent,True)
    if len(raw)>limit:raise ValueError('Private state exceeds size limit')
    if path.exists() or path.is_symlink():
        check(path)
        if exclusive:raise FileExistsError(path)
    encrypted=b'FMCW1\0'+_dpapi(raw,_entropy(purpose,path.name),True,limit+65530)
    if len(encrypted)>limit+65536:raise ValueError('Encrypted state exceeds size limit')
    tmp=path.parent/('.private-'+secrets.token_hex(16));handle=None;created=False
    try:
        with attributes(False) as attrs:
            handle=_open(tmp,GENERIC_WRITE|READ_CONTROL,0,CREATE_NEW,NO_REPARSE|0x80,attrs)
        created=True;_check_handle(handle)
        buffer=c.create_string_buffer(encrypted);written=DWORD()
        require(native().WriteFile(handle,buffer,len(encrypted),c.byref(written),None) and written.value==len(encrypted),
                'Short private state write')
        require(native().FlushFileBuffers(handle),'Cannot flush private state')
        native().CloseHandle(handle);handle=None
        check(tmp)
        if exclusive:os.rename(tmp,path)
        else:os.replace(tmp,path)
        check(path)
    finally:
        if handle is not None:native().CloseHandle(handle)
        if created and tmp.exists():tmp.unlink()

def cleanup(root):
    import re
    for path in check(root,True).glob('.private-*'):
        if not re.fullmatch(r'\.private-[0-9a-f]{32}',path.name):raise ValueError('Unexpected private temporary file')
        check(path);path.unlink()
