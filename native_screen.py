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

HOST='127.0.0.1'
PORT=8770
ORIGIN='http://127.0.0.1:8770'
GRIM='/usr/bin/grim'
MAX_BYTES=10*1024*1024
DEFAULT_BYTES=5*1024*1024


def available():
    return sys.platform.startswith('linux') and bool(os.environ.get('WAYLAND_DISPLAY')) and os.path.isfile(GRIM) and os.access(GRIM,os.X_OK)


def local_request(method,path,body=None,nonce=None):
    if path not in ('/screen-helper','/screen-claim','/screen-result'):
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


def capture_jpeg(active=lambda:True,max_bytes=DEFAULT_BYTES,output=None):
    """One fixed compositor capture, bounded in memory and time."""
    if not available() or not active():raise ValueError('Native Wayland capture unavailable')
    if type(max_bytes) is not int or not 1024*1024<=max_bytes<=MAX_BYTES:raise ValueError('Invalid image limit')
    if output is not None and (not isinstance(output,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',output)):raise ValueError('Invalid display name')
    argv=[GRIM,'-t','jpeg','-q','85','-s','1']+(['-o',output] if output is not None else [])+['-']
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


def step(active,announce):
    """Called only by the open native app, once per poll; never schedules capture."""
    if not available() or not active():return
    nonce=local_request('GET','/screen-helper')['nonce']
    if not active():return
    job=local_request('POST','/screen-claim',{},nonce).get('job')
    if not job:return
    encoded=None
    try:
        if active() and announce() and active():
            encoded=capture_jpeg(active,job.get('max_bytes',DEFAULT_BYTES),job.get('output'))
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    if active():
        local_request('POST','/screen-result',{'id':job['id'],'data':encoded},nonce)
