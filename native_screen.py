"""Native Wayland screenshot helper; no public listener or generic commands."""
import base64
import http.client
import json
import os
import selectors
import subprocess
import sys
import time
import re
import secrets

HOST='127.0.0.1'
PORT=8770
ORIGIN='http://127.0.0.1:8770'
GRIM='/usr/bin/grim'
SLURP='/usr/bin/slurp'
MAX_BYTES=10*1024*1024
DEFAULT_BYTES=5*1024*1024
HELPER_ID=secrets.token_hex(16)


def available():
    return sys.platform.startswith('linux') and bool(os.environ.get('WAYLAND_DISPLAY')) and os.path.isfile(GRIM) and os.access(GRIM,os.X_OK)


def local_request(method,path,body=None,nonce=None):
    if path not in ('/screen-helper','/screen-claim','/screen-result','/screen-helper-stop'):
        raise ValueError('Unsupported screen helper route')
    conn=http.client.HTTPConnection(HOST,PORT,timeout=3)
    try:
        headers={'Origin':ORIGIN}
        if body is not None:
            headers.update({'Content-Type':'application/json','X-Local-Nonce':nonce})
            body=json.dumps(body)
        conn.request(method,path,body=body,headers=headers)
        response=conn.getresponse()
        raw=response.read(4097)
        if len(raw)>4096 or response.status not in (200,204):
            raise ValueError('Local screen helper request failed')
        return json.loads(raw) if raw else {}
    finally:conn.close()


def capture_jpeg(active=lambda:True,max_bytes=DEFAULT_BYTES,output=None,geometry=None):
    """One fixed compositor capture, bounded in memory and time."""
    if not available() or not active():raise ValueError('Native Wayland capture unavailable')
    if type(max_bytes) is not int or not 1024*1024<=max_bytes<=MAX_BYTES:raise ValueError('Invalid image limit')
    if output is not None and (not isinstance(output,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',output)):raise ValueError('Invalid display name')
    if geometry is not None:
        if output is not None or not valid_geometry(geometry):raise ValueError('Invalid local region')
    argv=[GRIM,'-t','jpeg','-q','85','-s','1']+(['-g',geometry] if geometry is not None else ['-o',output] if output is not None else [])+['-']
    data=bytearray()
    with subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as child:
        try:
            deadline=time.monotonic()+5
            with selectors.DefaultSelector() as sel:
                sel.register(child.stdout,selectors.EVENT_READ)
                while True:
                    left=deadline-time.monotonic()
                    if left<=0 or not active():raise ValueError('Capture cancelled or timed out')
                    if not sel.select(min(left,.2)):continue
                    chunk=os.read(child.stdout.fileno(),min(65536,max_bytes+1-len(data)))
                    if not chunk:break
                    data.extend(chunk)
                    if len(data)>max_bytes:raise ValueError('Screenshot exceeds size limit')
            if child.wait(timeout=max(.01,deadline-time.monotonic()))!=0:
                raise ValueError('Compositor rejected screenshot')
            if not data.startswith(b'\xff\xd8\xff') or not data.endswith(b'\xff\xd9'):
                raise ValueError('Invalid screenshot output')
            return base64.b64encode(data).decode('ascii')
        finally:
            if child.poll() is None:child.kill();child.wait()


def valid_geometry(value):
    if not isinstance(value,str):return False
    match=re.fullmatch(r'(-?[0-9]{1,6}),(-?[0-9]{1,6}) ([1-9][0-9]{0,4})x([1-9][0-9]{0,4})',value)
    return bool(match and int(match[3])<=16384 and int(match[4])<=16384)


def pick_region(active):
    """Local interactive Wayland selection; cancellation never falls back to full screen."""
    if not active() or not os.path.isfile(SLURP) or not os.access(SLURP,os.X_OK):
        raise ValueError('Local region picker requires slurp')
    with subprocess.Popen([SLURP,'-f','%x,%y %wx%h'],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as child:
        try:
            deadline=time.monotonic()+18
            data=bytearray()
            with selectors.DefaultSelector() as sel:
                sel.register(child.stdout,selectors.EVENT_READ)
                while True:
                    left=deadline-time.monotonic()
                    if left<=0 or not active():raise ValueError('Region selection cancelled or timed out')
                    if not sel.select(min(left,.2)):continue
                    chunk=os.read(child.stdout.fileno(),129-len(data))
                    if not chunk:break
                    data.extend(chunk)
                    if len(data)>128:raise ValueError('Invalid region selection')
            if child.wait(timeout=max(.01,deadline-time.monotonic()))!=0 or not active():
                raise ValueError('Region selection cancelled')
            geometry=data.decode('ascii').rstrip('\n')
            if not valid_geometry(geometry):raise ValueError('Invalid region selection')
            return geometry
        finally:
            if child.poll() is None:child.kill();child.wait()


def step(active,announce,helper_id=None):
    """Called by the owner-started helper, once per poll; never schedules capture."""
    if not available() or not active():return
    nonce=local_request('GET','/screen-helper')['nonce']
    if not active():return
    backend='wayland' if os.path.isfile(SLURP) and os.access(SLURP,os.X_OK) else 'wayland-display'
    identity={'helper_id':helper_id} if helper_id is not None else {}
    job=local_request('POST','/screen-claim',{'backend':backend,**identity},nonce).get('job')
    if not job:return
    encoded=None
    try:
        if active() and announce() and active():
            if job.get('region'):
                # The bridge authorizes the exact claimed request throughout
                # selection. A revoke, expiry, restart or transport failure
                # terminates the picker; never switch to full-display capture.
                next_check=0
                allowed=True
                def live():
                    nonlocal next_check,allowed
                    if not active() or not allowed:return False
                    now=time.monotonic()
                    if now>=next_check:
                        try:
                            allowed=local_request('POST','/screen-claim',{'id':job['id'],**identity},nonce).get('active') is True
                        except (OSError,ValueError,http.client.HTTPException):
                            allowed=False
                        next_check=now+1
                    return allowed
                geometry=pick_region(live)
                if live():encoded=capture_jpeg(live,job.get('max_bytes',DEFAULT_BYTES),geometry=geometry)
            else:
                if helper_id is None or local_request('POST','/screen-claim',{'id':job['id'],**identity},nonce).get('active') is True:
                    encoded=capture_jpeg(active,job.get('max_bytes',DEFAULT_BYTES),job.get('output'))
                    if helper_id is not None and local_request('POST','/screen-claim',{'id':job['id'],**identity},nonce).get('active') is not True:encoded=None
    except (OSError,ValueError,UnicodeError,http.client.HTTPException,subprocess.SubprocessError):
        encoded=None
    if active():
        local_request('POST','/screen-result',{'id':job['id'],'data':encoded,**identity},nonce)


def release(helper_id):
    try:
        nonce=local_request('GET','/screen-helper')['nonce']
        local_request('POST','/screen-helper-stop',{'helper_id':helper_id},nonce)
    except (OSError,ValueError,KeyError,http.client.HTTPException):pass
