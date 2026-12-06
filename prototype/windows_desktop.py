"""Optional, versioned Windows desktop distribution. No remote native control.

Only a package explicitly pinned in the checked-out source can be downloaded.
No latest-release resolution, arbitrary URLs, executable search, or zip extraction.
Existing portable/headless behavior remains available.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

RELEASE = "https://github.com/0PeterAdel/free-device-to-mcp/releases/download/"
WEBVIEW2_PAGE = "https://developer.microsoft.com/microsoft-edge/webview2/"
WEBVIEW2_BOOTSTRAPPER = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
MAX_BOOTSTRAPPER = 8 * 1024 * 1024
MAX_PACKAGE = 180 * 1024 * 1024
CHUNK = 1024 * 1024
ARCHES = {"amd64": "win-x64", "x86_64": "win-x64", "arm64": "win-arm64", "aarch64": "win-arm64", "x86": "win-x86", "i386": "win-x86", "i686": "win-x86"}

class PackageError(RuntimeError):
    pass

def architecture(environ=None, machine=None):
    env=os.environ if environ is None else environ
    value=env.get('PROCESSOR_ARCHITEW6432') or env.get('PROCESSOR_ARCHITECTURE') or (platform.machine() if machine is None else machine)
    return ARCHES.get(value.lower())

def package_spec(root, rid):
    if rid not in set(ARCHES.values()):return None
    try:
        data=json.loads((Path(root)/'windows'/'desktop-packages.json').read_text(encoding='utf-8'))
        if data.get('schema')!=1:return None
        tag=data.get('tag')
        if not isinstance(tag,str) or not re.fullmatch(r'windows-desktop-v[0-9]+(?:\.[0-9]+){0,2}',tag):return None
        entry=data['packages'][rid]
        name='FreeMCP.Desktop-'+rid+'.exe'
        size=entry['size'];sha=entry['sha256']
        if type(size) is not int or not 0<size<=MAX_PACKAGE or not isinstance(sha,str) or not re.fullmatch(r'[0-9a-f]{64}',sha):return None
        return {'tag':tag,'name':name,'size':size,'sha256':sha,'url':RELEASE+tag+'/'+name}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return None

def valid_package(path,spec):
    try:
        if not path.is_file() or path.stat().st_size!=spec['size']:return False
        digest=hashlib.sha256()
        with path.open('rb') as handle:
            for block in iter(lambda:handle.read(CHUNK),b''):digest.update(block)
        return digest.hexdigest()==spec['sha256']
    except OSError:return False

class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    """Only the official initial URL and known GitHub HTTPS release CDN."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u=urllib.parse.urlsplit(newurl)
        if u.scheme!='https' or u.username is not None or u.password is not None or u.port not in (None,443) or u.hostname not in ('release-assets.githubusercontent.com','objects.githubusercontent.com','github-releases.githubusercontent.com'):
            raise PackageError('Unexpected package redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch_package(path,spec):
    path.parent.mkdir(parents=True,exist_ok=True)
    opener=urllib.request.build_opener(ReleaseRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.download-',suffix='.tmp',delete=False) as out:
            tmp=Path(out.name)
            digest=hashlib.sha256();total=0;deadline=time.monotonic()+180
            with opener.open(urllib.request.Request(spec['url'],headers={'User-Agent':'FreeMCP-desktop'}),timeout=15) as response:
                while True:
                    if time.monotonic()>deadline:raise PackageError('Package download timed out')
                    block=response.read(CHUNK)
                    if not block:break
                    total+=len(block)
                    if total>spec['size']:raise PackageError('Unexpected package size')
                    digest.update(block);out.write(block)
            if total!=spec['size'] or digest.hexdigest()!=spec['sha256']:raise PackageError('Package verification failed')
            out.flush();os.fsync(out.fileno())
        tmp.replace(path)
    finally:
        if tmp is not None:
            try:tmp.unlink(missing_ok=True)
            except OSError:pass

def runtime_present():
    """Microsoft Evergreen client registration in both registry views/scopes."""
    if os.name!='nt':return False
    import winreg
    key=r'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY,0):
            try:
                with winreg.OpenKey(hive,key,0,winreg.KEY_READ|view) as handle:
                    version=winreg.QueryValueEx(handle,'pv')[0]
                if isinstance(version,str) and re.fullmatch(r'\d+(?:\.\d+){3}',version) and any(int(x)>0 for x in version.split('.')):return True
            except OSError:pass
    return False

class MicrosoftRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u=urllib.parse.urlsplit(newurl)
        host=u.hostname or ''
        if u.scheme!='https' or u.username is not None or u.password is not None or u.port not in (None,443) or not (host in ('go.microsoft.com','download.microsoft.com','delivery.mp.microsoft.com') or host.endswith('.delivery.mp.microsoft.com')):
            raise PackageError('Unexpected Microsoft installer redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def download_bootstrapper(path):
    opener=urllib.request.build_opener(MicrosoftRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with opener.open(urllib.request.Request(WEBVIEW2_BOOTSTRAPPER,headers={'User-Agent':'FreeMCP-desktop'}),timeout=15) as response:
        payload=response.read(MAX_BOOTSTRAPPER+1)
    if not payload or len(payload)>MAX_BOOTSTRAPPER:raise PackageError('Unexpected WebView2 installer size')
    path.write_bytes(payload)

def microsoft_signature(path):
    # Use the Windows trust provider, not a string found inside the executable.
    # Pass the path as data, never as PowerShell source; no profile or elevation.
    root=os.environ.get('SystemRoot')
    if not root or not Path(root).is_absolute():return False
    powershell=Path(root)/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if not powershell.is_file():return False
    env={**os.environ,'FREEMCP_WEBVIEW2_INSTALLER':str(path)}
    script=("$s=Get-AuthenticodeSignature -LiteralPath $env:FREEMCP_WEBVIEW2_INSTALLER;"
            "if ($s.Status -eq 'Valid' -and $s.SignerCertificate -and "
            "$s.SignerCertificate.GetNameInfo([System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName,$false) -eq 'Microsoft Corporation') { exit 0 }; exit 1")
    try:
        result=subprocess.run([str(powershell),'-NoLogo','-NoProfile','-NonInteractive','-Command',script],
            env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=30,check=False)
        return result.returncode==0
    except (OSError,subprocess.SubprocessError):return False

def install_runtime():
    """Only called after explicit local consent, using Microsoft's signed installer."""
    try:
        with tempfile.TemporaryDirectory(prefix='freemcp-webview2-') as folder:
            installer=Path(folder)/'MicrosoftEdgeWebview2Setup.exe'
            download_bootstrapper(installer)
            if not microsoft_signature(installer):raise PackageError('Microsoft installer signature unavailable or invalid')
            result=subprocess.run([str(installer),'/silent','/install'],stdin=subprocess.DEVNULL,timeout=180,check=False)
            if result.returncode!=0:return False
        return runtime_present()
    except (OSError,ValueError,PackageError,subprocess.SubprocessError):return False

def confirm(prompt):
    if not sys.stdin.isatty():return False
    try:return input(prompt+' [y/N] ').strip().lower() in ('y','yes')
    except (EOFError,KeyboardInterrupt):return False

def launch_native(root,python,origin,minutes):
    if os.name!='nt':return None
    rid=architecture();spec=package_spec(root,rid)
    if spec is None:return None
    local=os.environ.get('LOCALAPPDATA')
    if not local or not Path(local).is_absolute():return None
    if not runtime_present():
        print('WebView2 Runtime is missing. Microsoft terms and download: '+WEBVIEW2_PAGE,flush=True)
        if not confirm('Install Microsoft WebView2 Runtime from Microsoft for this user, without elevation?') or not install_runtime():
            print('WebView2 unavailable; using browser mode.',flush=True)
            return None
    target=Path(local)/'FreeMCP'/'desktop'/spec['tag']/spec['sha256']/spec['name']
    try:
        if not valid_package(target,spec):
            if not confirm(f'Download the verified FreeMCP desktop package ({spec["size"]//1048576+1} MiB), without administrator access?'):return None
            fetch_package(target,spec)
        if not valid_package(target,spec):raise PackageError('Package verification failed')
        # The source-pinned digest is checked every launch. The current OS user
        # remains the trust boundary; this is not protection against same-user malware.
        result=subprocess.run([str(target),str(Path(python).resolve()),str(Path(root).resolve()),origin or '',str(minutes) if minutes is not None else 'none'],cwd=root,check=False)
        return None if result.returncode==42 else result.returncode
    except (OSError,ValueError,PackageError,urllib.error.URLError):
        print('Native desktop package unavailable or invalid; using browser mode.',flush=True)
        return None
