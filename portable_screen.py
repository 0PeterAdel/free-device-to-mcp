#!/usr/bin/env python3
"""Owner-started, foreground console helper for non-interactive display snapshots.

Owner-started directly or with the local Windows app, never remotely launched.
No app activation, input injection, recording or permission escalation. Run in the interactive desktop session as a regular user.
The console remains visible to the owner and logs each individual capture.
"""
import argparse
import base64
import ctypes
import importlib.util
import http.client
import tempfile
import io
import os
from pathlib import Path
import subprocess
import sys
import time

import native_screen
from native_screen import local_request, MAX_BYTES, DEFAULT_BYTES
from prototype.screen_access import BACKENDS

POLL_SECONDS=2
MAX_PIXELS=40_000_000


def mac_permission():
    try:
        cg=ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
        check=cg.CGPreflightScreenCaptureAccess
        check.argtypes=[]
        check.restype=ctypes.c_bool
        return bool(check())
    except (OSError,AttributeError):
        return False


def backend(platform=None,environ=None):
    platform=sys.platform if platform is None else platform
    env=os.environ if environ is None else environ
    if platform=='win32':return 'windows'
    if platform=='darwin':return 'macos'
    # An XWayland DISPLAY inside Wayland is not the X11 desktop. Never
    # switch to a compositor tool that might open an interactive picker.
    if platform.startswith('linux') and env.get('DISPLAY') and not env.get('WAYLAND_DISPLAY') and env.get('XDG_SESSION_TYPE','').lower()=='x11':
        return 'x11'
    return None


def available(mode):
    if mode not in ('windows','macos','x11'):return False
    if mode=='macos':return mac_permission() and os.path.isfile('/usr/sbin/screencapture')
    if importlib.util.find_spec('PIL') is None:return False
    return True


def capture_frame(mode,max_bytes,grab=None):
    """Capture one visible desktop image, without changing focus or launching UI."""
    if mode not in ('windows','x11') or mode!=backend() or not available(mode):
        raise ValueError('Local screen backend unavailable or permission missing')
    if type(max_bytes) is not int or not 1024*1024<=max_bytes<=MAX_BYTES:
        raise ValueError('Invalid image limit')
    if grab is None:
        from PIL import ImageGrab
        grab=ImageGrab.grab
    if mode=='windows':
        image=grab(all_screens=False)
    else:
        # Explicit display name prevents Pillow's external screenshot fallback.
        image=grab(xdisplay=os.environ['DISPLAY'])
    try:
        w,h=image.size
        if not 0<w*h<=MAX_PIXELS:raise ValueError('Display exceeds pixel budget')
        with image.convert('RGB') as rgb,io.BytesIO() as buffer:
            rgb.save(buffer,format='JPEG',quality=85)
            if buffer.tell()>max_bytes:raise ValueError('Screenshot exceeds local limit')
            raw=buffer.getvalue()
        if not raw.startswith(b'\xff\xd8\xff') or not raw.endswith(b'\xff\xd9'):
            raise ValueError('Invalid JPEG output')
        return raw
    finally:
        image.close()


def capture_bounded(mode,max_bytes):
    if mode!=backend() or not available(mode) or type(max_bytes) is not int or not 1024*1024<=max_bytes<=MAX_BYTES:
        raise ValueError('Local screen backend or limit unavailable')
    if mode=='macos':
        # Fixed absolute system utility, main display only, no UI or sound.
        # Parent owns the private directory and cleans it even on timeout.
        with tempfile.TemporaryDirectory(prefix='freemcp-screen-') as directory:
            target=Path(directory)/'frame.jpg'
            r=subprocess.run(['/usr/sbin/screencapture','-x','-m','-t','jpg',str(target)],
                             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5,check=False)
            if r.returncode or not target.is_file() or not 4<=target.stat().st_size<=max_bytes:
                raise ValueError('macOS capture failed or exceeded local limit')
            with target.open('rb') as handle:raw=handle.read(max_bytes+1)
            if len(raw)>max_bytes or not raw.startswith(b'\xff\xd8\xff') or not raw.endswith(b'\xff\xd9'):
                raise ValueError('Invalid JPEG output')
            return base64.b64encode(raw).decode('ascii')
    # Fixed local child process, no shell and no command line from the provider.
    # CREATE_NO_WINDOW prevents a new console stealing focus on Windows; the
    # owner-started parent console remains visible and logs each capture.
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0) if sys.platform=='win32' else 0
    r=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--capture-once',mode,str(max_bytes)],
                     stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                     timeout=5,creationflags=flags,check=False)
    if r.returncode or not 4<=len(r.stdout)<=max_bytes:
        raise ValueError('Display capture failed or exceeded local limit')
    return base64.b64encode(r.stdout).decode('ascii')


def step(mode,announce,request=local_request,capture=capture_bounded,helper_id=None):
    nonce=request('GET','/screen-helper')['nonce']
    identity={'helper_id':helper_id} if helper_id is not None else {}
    job=request('POST','/screen-claim',{'backend':mode,**identity},nonce).get('job')
    if not job:return
    encoded=None
    try:
        # A portable helper never substitutes a display for a selected region.
        if job.get('backend')!=mode or job.get('region') or job.get('output') is not None:
            raise ValueError('Unsupported capture scope')
        if announce() and request('POST','/screen-claim',{'id':job['id'],**identity},nonce).get('active') is True:
            encoded=capture(mode,job.get('max_bytes',DEFAULT_BYTES))
            if request('POST','/screen-claim',{'id':job['id'],**identity},nonce).get('active') is not True:
                encoded=None
    except (OSError,ValueError,http.client.HTTPException,subprocess.SubprocessError):
        encoded=None
    request('POST','/screen-result',{'id':job['id'],'data':encoded,**identity},nonce)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture-once',nargs=2,metavar=('BACKEND','MAX_BYTES'),help=argparse.SUPPRESS)
    args=parser.parse_args(argv)
    mode=backend()
    if args.capture_once:
        try:
            raw=capture_frame(args.capture_once[0],int(args.capture_once[1]))
            sys.stdout.buffer.write(raw)
            return 0
        except (OSError,ValueError,ImportError):
            return 1
    wayland=native_screen.available()
    if wayland:
        mode='wayland' if os.path.isfile(native_screen.SLURP) and os.access(native_screen.SLURP,os.X_OK) else 'wayland-display'
    if not wayland and (mode is None or not available(mode)):
        print('No supported display backend. Install Pillow locally on Windows/X11 if needed; on macOS grant Screen Recording in System Settings yourself. Wayland requires a compositor supporting grim. No capture attempted.')
        return 1
    print('FreeMCP screen helper — '+mode+' — '+BACKENDS[mode]['scope'])
    print('This does not grant access. Choose the provider and approve Screen access in the local dashboard. Each capture is logged here; Ctrl+C stops the helper. No app will be opened or focused by this helper.')
    def announce():
        print(time.strftime('%H:%M:%S')+' — One authorized display snapshot requested',flush=True)
        return True
    try:
        while True:
            try:
                if wayland:native_screen.step(lambda:True,announce,helper_id=native_screen.HELPER_ID)
                else:step(mode,announce,helper_id=native_screen.HELPER_ID)
            except (OSError,ValueError,KeyError,http.client.HTTPException,subprocess.SubprocessError):pass
            time.sleep(POLL_SECONDS)
    except KeyboardInterrupt:
        print('\nScreen helper stopped. Revoking its temporary screen grant.')
    finally:
        native_screen.release(native_screen.HELPER_ID)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
