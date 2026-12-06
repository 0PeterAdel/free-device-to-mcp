"""Process-boundary reliability test; synthetic providers, no ngrok or real account."""
import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.parse import urlencode

from prototype import windows_private as wp


FIXTURE=r"""
import json,os,secrets,sys,threading,time
from pathlib import Path
from collections import deque
from http.server import HTTPServer
from socketserver import TCPServer
from prototype import free_device_to_mcp as m
from prototype.client_registry import ClientRegistry
from prototype.oauth_sessions import OAuthSessions
from prototype.job_archive import JobArchive
root=Path(sys.argv[1]);phase=sys.argv[2];base='https://fixture.ngrok-free.dev'
print('fixture: storage setup',flush=True)
registry=ClientRegistry(base,root/'registry')
store=OAuthSessions(base,root/'sessions')
if phase=='initial':
    for letter,provider,redirect in [('a','chatgpt',m.REDIRECT),('b','claude','https://claude.ai/api/mcp/auth_callback'),('c','gemini','https://oauth-redirect.googleusercontent.com/r/fixture')]:
        cid=letter*43
        registry.remember(cid,{'redirect_uris':[redirect],'method':'none','secret':None,'grants':['authorization_code','refresh_token']})
        now=int(time.time())
        store.replace(cid,{'provider':provider,'access':m.digest('fixture-access-'+letter),'access_exp':now+600,'refresh':m.digest('fixture-refresh-'+letter),'expires':now+3600})
    archive=JobArchive(base+'/mcp',root/'history');archive.enable()
else:
    archive=JobArchive.open_if_enabled(base+'/mcp',root/'history')
print('fixture: storage ready',flush=True)
class LoopbackServer(HTTPServer):
    def server_bind(self):
        # Avoid platform reverse-DNS/hostname lookup on an isolated IP fixture.
        TCPServer.server_bind(self)
        self.server_name='127.0.0.1';self.server_port=self.server_address[1]
server=LoopbackServer(('127.0.0.1',0),m.Handler)
print('fixture: bound',flush=True)
server.base=base;server.resource=base+'/mcp';server.deadline=time.monotonic()+90
server.clients=registry.clients.copy();server.client_registry=registry;server.oauth_sessions=store
server.tokens={};server.refresh={};server.paired_providers={};server.workspace_owners={}
server.pending={};server.codes={};server.jobs={};server.archive_owners={};server.job_archive=archive
server.jobs_lock=threading.Lock();server.auth_lock=threading.RLock();server.audit_lock=threading.Lock()
server.audit=deque();server.audit_seq=0;server.completed=0;server.full_until=0
server.bridge_instance=secrets.token_hex(12);server.history_error=False
m.restore_oauth_sessions(server)
print('fixture: restored',flush=True)
if phase=='initial':m.select_full_access(server,1)
# Fixture-only local control: revocation is performed in the server process.
class Handler(m.Handler):
    def do_POST(self):
        if self.path=='/fixture-revoke':
            m.forget_provider(self.server,'chatgpt');self.send(204);return
        if self.path=='/fixture-review':
            m.clear_startup_access(self.server);self.server.full_until=0;self.send(204);return
        super().do_POST()
server.RequestHandlerClass=Handler
ready=root/'ready';tmp=root/'ready.tmp'
tmp.write_text(json.dumps({'port':server.server_port,'instance':server.bridge_instance}))
tmp.replace(ready)
server.serve_forever()
"""


@unittest.skipUnless(wp.supported(),'Private native storage backend required')
class ProcessRecoveryTests(unittest.TestCase):
    def test_transport_disconnect_process_restart_and_provider_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);process=None
            log=root/'fixture.log'
            def stop():
                nonlocal process
                if process is not None:
                    process.kill()
                    process.wait(timeout=15)
                    process=None
            def start(phase):
                nonlocal process
                (root/'ready').unlink(missing_ok=True)
                with log.open('wb') as handle:
                    process=subprocess.Popen([sys.executable,'-c',FIXTURE,str(root),phase],stdout=handle,stderr=subprocess.STDOUT)
                deadline=time.monotonic()+60
                while time.monotonic()<deadline:
                    if process.poll() is not None:self.fail('Isolated bridge fixture exited: '+log.read_text(errors='replace')[-2000:])
                    if (root/'ready').exists():return json.loads((root/'ready').read_text())
                    time.sleep(.05)
                self.fail('Isolated bridge did not become ready: '+log.read_text(errors='replace')[-2000:])
            def request(port,path,data=None,token='fixture-access-a',form=False):
                conn=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
                headers={'Content-Type':'application/x-www-form-urlencoded' if form else 'application/json'}
                if token:headers['Authorization']='Bearer '+token
                try:
                    conn.request('POST',path,urlencode(data) if form else json.dumps(data or {}),headers)
                    response=conn.getresponse();raw=response.read()
                    return response.status,json.loads(raw) if raw else None
                finally:conn.close()
            def payload(name,args):
                return {'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':args}}
            def call(port,name,args,token='fixture-access-a',error=False):
                status,body=request(port,'/mcp',payload(name,args),token)
                self.assertEqual(status,200)
                result=body['result']
                self.assertEqual(result.get('isError',False),error,result)
                content=result['content'][0]['text']
                return content if error else json.loads(content)
            try:
                first=start('initial');port=first['port']
                ids=[]
                for letter in 'abc':
                    ids.append(call(port,'list_workspaces',{},'fixture-access-'+letter)['workspaces'][0]['id'])
                self.assertEqual(len(set(ids)),3)
                marker=root/'side-effect'
                argv=[sys.executable,'-c',"import pathlib,sys,time; p=pathlib.Path(sys.argv[1]); p.write_text(p.read_text()+'x' if p.exists() else 'x'); time.sleep(.7); sys.stdout.write('z'*20000)",str(marker)]
                args={'argv':argv,'cwd':str(root),'reason':'Synthetic transport recovery','request_id':'recovery-key-01','expected_bridge_instance':first['instance']}
                # Send a complete HTTP request, then disconnect before reading its reply.
                raw=json.dumps(payload('request_command',args)).encode()
                with socket.create_connection(('127.0.0.1',port),timeout=5) as conn:
                    conn.sendall(b'POST /mcp HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer fixture-access-a\r\nContent-Type: application/json\r\nContent-Length: '+str(len(raw)).encode()+b'\r\nConnection: close\r\n\r\n'+raw)
                accepted=call(port,'request_command',args)
                jid=accepted['id'];deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    job=call(port,'command_status',{'id':jid})
                    if job['status']=='success':break
                    self.assertIn(job['status'],('queued','running'));time.sleep(.1)
                self.assertEqual(job['status'],'success')
                self.assertEqual(marker.read_text(),'x')
                stop()
                second=start('restart');port=second['port']
                self.assertNotEqual(second['instance'],first['instance'])
                self.assertEqual(call(port,'get_capabilities',{})['access_mode'],'full')
                for i,letter in enumerate('abc'):
                    self.assertEqual(call(port,'list_workspaces',{},'fixture-access-'+letter)['workspaces'][0]['id'],ids[i])
                saved=call(port,'read_saved_job',{'id':jid})
                self.assertEqual(saved['status'],'success')
                self.assertEqual(saved['stdout_available_chars'],20000)
                self.assertTrue(saved['stdout_has_more'])
                self.assertEqual(call(port,'read_saved_job',{'id':jid,'stdout_offset':8192})['stdout_next_offset'],16384)
                self.assertIn('archived',call(port,'request_command',{**args,'expected_bridge_instance':second['instance']},error=True))
                self.assertEqual(marker.read_text(),'x')
                call(port,'read_saved_job',{'id':jid},'fixture-access-b',error=True)
                refresh={'grant_type':'refresh_token','client_id':'a'*43,'refresh_token':'fixture-refresh-a'}
                status,new=request(port,'/token',refresh,token=None,form=True)
                self.assertEqual(status,200)
                self.assertEqual(request(port,'/token',refresh,token=None,form=True)[0],400)
                self.assertEqual(request(port,'/mcp',payload('list_workspaces',{}))[0],401)
                self.assertEqual(call(port,'read_saved_job',{'id':jid},new['access_token'])['status'],'success')
                self.assertEqual(request(port,'/fixture-review')[0],204)
                self.assertEqual(call(port,'get_capabilities',{},new['access_token'])['access_mode'],'review')
                self.assertEqual(request(port,'/fixture-revoke')[0],204)
                self.assertEqual(request(port,'/mcp',payload('read_saved_job',{'id':jid}),new['access_token'])[0],401)
                stop()
                third=start('restart')
                self.assertEqual(request(third['port'],'/mcp',payload('list_workspaces',{}),new['access_token'])[0],401)
                self.assertEqual(call(third['port'],'get_capabilities',{},'fixture-access-b')['access_mode'],'review')
                self.assertEqual(marker.read_text(),'x')
            finally:stop()
