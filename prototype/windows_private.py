"""Windows private state. No elevation, UI, plaintext fallback or machine DPAPI.

The root and each managed subdirectory have an explicit current-user DACL.
Reject reparse points, hardlinked files, unexpected ownership/ACL and non-local
volumes. Same-user processes and administrators are not a security boundary.
All native calls require the optional pywin32 package.
"""
import hashlib
import os
from pathlib import Path
import stat
import secrets


def available():
    if os.name!='nt':return False
    try:
        import win32api,win32con,win32security,win32crypt,win32file,pywintypes
        return True
    except ImportError:return False


def supported():
    return os.name=='posix' or available()


def _modules():
    if not available():raise ValueError('Windows private storage requires pywin32')
    import win32api,win32con,win32security,win32crypt,win32file,pywintypes
    return win32api,win32con,win32security,win32crypt,win32file,pywintypes


def _sid():
    api,con,security,*_=_modules()
    token=security.OpenProcessToken(api.GetCurrentProcess(),con.TOKEN_QUERY)
    try:return security.GetTokenInformation(token,security.TokenUser)[0]
    finally:token.Close()


def _attributes(directory):
    _,_,security,_,_,types=_modules()
    sid=security.ConvertSidToStringSid(_sid())
    descriptor=security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        'O:'+sid+'D:P(A;'+('OICI' if directory else '')+';FA;;;'+sid+')',1)
    attrs=types.SECURITY_ATTRIBUTES()
    attrs.SECURITY_DESCRIPTOR=descriptor
    attrs.bInheritHandle=False
    return attrs


def _check_chain(path):
    path=Path(os.path.abspath(path))
    if not path.drive or path.drive.startswith('\\\\'):
        raise ValueError('Private storage requires a local Windows drive')
    api,_,_,_,file,types=_modules()
    # DRIVE_FIXED=3, NTFS only (ACL and atomic rename semantics).
    try:valid=file.GetDriveType(path.anchor)==3 and api.GetVolumeInformation(path.anchor)[4].upper()=='NTFS'
    except types.error:raise ValueError('Private storage volume unavailable') from None
    if not valid:raise ValueError('Private storage requires a fixed NTFS volume')
    for item in reversed((path,*path.parents)):
        info=item.lstat()
        if getattr(info,'st_file_attributes',0)&0x400 or stat.S_ISLNK(info.st_mode):
            raise ValueError('Private storage reparse points are not allowed')
    return path


def check(path,directory=False):
    path=_check_chain(path)
    info=path.lstat()
    if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink==1):
        raise ValueError('Invalid private storage object')
    _,_,security,_,_,types=_modules()
    try:
        sid=_sid()
        sd=security.GetNamedSecurityInfo(str(path),security.SE_FILE_OBJECT,
                                         security.OWNER_SECURITY_INFORMATION|security.DACL_SECURITY_INFORMATION)
    except types.error:raise ValueError('Cannot verify Windows private ACL') from None
    dacl=sd.GetSecurityDescriptorDacl()
    if sd.GetSecurityDescriptorOwner()!=sid or dacl is None or dacl.GetAceCount()!=1:
        raise ValueError('Windows private storage must be current-user only')
    header,mask,ace_sid=dacl.GetAce(0)
    if header[0]!=0 or ace_sid!=sid or mask&0x1f01ff!=0x1f01ff or header[1]&0x08:
        raise ValueError('Unexpected Windows private storage ACL')
    return path


def directory(path):
    path=Path(os.path.abspath(path))
    _check_chain(path.parent)
    _,_,_,_,file,types=_modules()
    try:file.CreateDirectory(str(path),_attributes(True))
    except types.error as exc:
        if exc.winerror!=183:raise ValueError('Cannot create private Windows directory') from None
    return check(path,True)


def default_root(purpose):
    root=os.environ.get('LOCALAPPDATA')
    if not root or not Path(root).is_absolute():raise ValueError('Windows LOCALAPPDATA unavailable')
    return directory(directory(Path(root)/'FreeMCP-private-v1')/purpose)


class Lease:
    """Exclusive per-store file handle; OS releases it after crash/exit."""
    def __init__(self,root,name='.lock'):
        self.handle=None
        root=check(root,True)
        path=root/name
        _,con,_,_,file,types=_modules()
        try:
            if path.exists() or path.is_symlink():check(path)
            self.handle=file.CreateFile(str(path),con.GENERIC_READ|con.GENERIC_WRITE,0,
                _attributes(False),con.OPEN_ALWAYS,0x00200000|con.FILE_ATTRIBUTE_NORMAL,None)
            # The same open handle is checked without reopening the locked file.
            _,_,security,_,_,_=_modules()
            sd=security.GetSecurityInfo(self.handle,security.SE_FILE_OBJECT,
                                        security.OWNER_SECURITY_INFORMATION|security.DACL_SECURITY_INFORMATION)
            acl=sd.GetSecurityDescriptorDacl();sid=_sid()
            if sd.GetSecurityDescriptorOwner()!=sid or acl is None or acl.GetAceCount()!=1:
                raise ValueError('Invalid private lock ACL')
            header,mask,ace_sid=acl.GetAce(0)
            if header[0]!=0 or ace_sid!=sid or mask&0x1f01ff!=0x1f01ff or header[1]&0x08:
                raise ValueError('Invalid private lock ACL')
            attrs=file.GetFileInformationByHandle(self.handle)
            if attrs[0]&0x400 or attrs[0]&0x10 or attrs[7]!=1:raise ValueError('Invalid private lock object')
        except (types.error,ValueError):
            self.close();raise ValueError('Private Windows store unavailable or already open') from None

    def close(self):
        if getattr(self,'handle',None) is not None:self.handle.Close();self.handle=None

    def __del__(self):
        self.close()


def _entropy(purpose,name):
    return hashlib.sha256(('FreeMCP-private-v1\0'+purpose+'\0'+name).encode()).digest()


def read(path,purpose,limit):
    path=check(path)
    with path.open('rb') as handle:encrypted=handle.read(limit+65537)
    if len(encrypted)>limit+65536 or not encrypted.startswith(b'FMCW1\0'):
        raise ValueError('Invalid encrypted Windows state')
    _,_,_,crypt,_,types=_modules()
    try:_,raw=crypt.CryptUnprotectData(encrypted[6:],_entropy(purpose,path.name),None,None,1)
    except types.error:raise ValueError('Cannot decrypt Windows private state') from None
    if len(raw)>limit:raise ValueError('Private state exceeds size limit')
    return raw


def write(path,purpose,raw,limit,*,exclusive=False):
    path=Path(path);check(path.parent,True)
    if len(raw)>limit:raise ValueError('Private state exceeds size limit')
    if path.exists() or path.is_symlink():
        check(path)
        if exclusive:raise FileExistsError(path)
    _,_,_,crypt,_,types=_modules()
    try:encrypted=b'FMCW1\0'+crypt.CryptProtectData(raw,'FreeMCP private state',_entropy(purpose,path.name),None,None,1)
    except types.error:raise ValueError('Cannot encrypt Windows private state') from None
    if len(encrypted)>limit+65536:raise ValueError('Encrypted state exceeds size limit')
    _,con,_,_,file,types=_modules()
    tmp=path.parent/('.private-'+secrets.token_hex(16))
    handle=None;created=False
    try:
        handle=file.CreateFile(str(tmp),con.GENERIC_WRITE,0,_attributes(False),con.CREATE_NEW,con.FILE_ATTRIBUTE_NORMAL,None)
        created=True
        status,written=file.WriteFile(handle,encrypted)
        if status or written!=len(encrypted):raise ValueError('Short private state write')
        file.FlushFileBuffers(handle);handle.Close();handle=None
        check(tmp)
        if exclusive:os.rename(tmp,path)
        else:os.replace(tmp,path)
        check(path)
    except types.error:raise ValueError('Cannot write encrypted Windows state') from None
    finally:
        if handle is not None:handle.Close()
        if created and tmp.exists():tmp.unlink()


def cleanup(root):
    import re
    for path in check(root,True).glob('.private-*'):
        if not re.fullmatch(r'\.private-[0-9a-f]{32}',path.name):raise ValueError('Unexpected private temporary file')
        check(path);path.unlink()
