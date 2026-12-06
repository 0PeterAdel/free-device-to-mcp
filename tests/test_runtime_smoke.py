"""Loopback-only smoke coverage for the experimental M03.3 runtime."""
import importlib.util
from pathlib import Path
import hashlib
import http.client
import json
import socket
import sys
import tempfile
from unittest.mock import patch
import threading
import time
from collections import deque
import unittest
from http.server import HTTPServer

SOURCE = Path(__file__).resolve().parents[1] / "prototype" / "free_device_to_mcp.py"
SPEC = importlib.util.spec_from_file_location("device_mcp_prototype", SOURCE)
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

class RuntimeSmokeTests(unittest.TestCase):
    def setUp(self):
        self.s = HTTPServer(("127.0.0.1", 0), m.Handler)
        s = self.s
        s.base = "https://example.invalid"
        s.resource = s.base + "/mcp"
        s.deadline = time.monotonic() + 60
        s.tokens = {}
        s.audit = deque(maxlen=200)
        s.audit_lock = threading.Lock()
        s.audit_seq = 0
        s.completed = 0
        s.jobs = {}
        s.jobs_lock = threading.Lock()
        s.full_until = 0
        self.worker = threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.worker.start()
        self.addCleanup(s.server_close)
        self.addCleanup(self.worker.join, 2)
        self.addCleanup(s.shutdown)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=5)
        try:
            hdr = dict(headers or {})
            if body is not None:
                hdr["Content-Type"] = "application/json"
                body = json.dumps(body)
            conn.request(method, path, body=body, headers=hdr)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def rpc(self, method, params=None, headers=None):
        status, raw = self.request("POST", "/mcp", {"jsonrpc":"2.0","id":1,"method":method,"params":params or {}}, headers)
        self.assertEqual(status, 200)
        return json.loads(raw)

    def test_local_maintenance_blocks_new_calls_and_releases(self):
        s=self.s;s.auth_lock=threading.RLock();s.ui_nonce="fixture"
        ui=HTTPServer(("127.0.0.1",0),m.Dashboard);ui.mcp=s
        worker=threading.Thread(target=ui.serve_forever,kwargs={"poll_interval":.05},daemon=True);worker.start()
        self.addCleanup(ui.server_close);self.addCleanup(worker.join,2);self.addCleanup(ui.shutdown)
        owner="a"*32
        def reserve(enable,nonce="fixture",identity=owner):
            conn=http.client.HTTPConnection("127.0.0.1",ui.server_port,timeout=5)
            try:
                conn.request("POST","/update-maintenance",json.dumps({"owner":identity,"enable":enable}),{"Content-Type":"application/json","Origin":"http://127.0.0.1:"+str(ui.server_port),"X-Local-Nonce":nonce})
                res=conn.getresponse();res.read();return res.status
            finally:conn.close()
        self.assertEqual(reserve(True,nonce="wrong"),403)
        s.jobs["busy"]={"status":"running"}
        self.assertEqual(reserve(True),409)
        s.jobs.clear()
        self.assertEqual(reserve(True),204)
        self.assertEqual(reserve(False,identity="b"*32),409)
        token=m.secret();s.tokens[m.digest(token)]={"exp":time.monotonic()+30,"resource":s.resource,"scope":m.SCOPE}
        body={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"run_probe","arguments":{}}}
        headers={"Authorization":"Bearer "+token}
        self.assertEqual(self.request("POST","/mcp",body,headers)[0],503)
        self.assertEqual(s.completed,0)
        self.assertEqual(reserve(False),204)
        self.assertEqual(self.request("POST","/mcp",body,headers)[0],200)

    def test_initialize_icon_version(self):
        new = self.rpc("initialize", {"protocolVersion":"2025-11-25"})["result"]
        self.assertEqual(new["serverInfo"]["version"], "0.3.3")
        self.assertEqual(new["serverInfo"]["icons"][0]["src"], self.s.base + "/icon.png")
        old = self.rpc("initialize", {"protocolVersion":"2025-06-18"})["result"]
        self.assertNotIn("icons", old["serverInfo"])

    def test_head_discovery_challenge_without_body(self):
        conn=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=5)
        try:
            conn.request('HEAD','/mcp')
            r=conn.getresponse()
            self.assertEqual(r.status,401)
            self.assertIn('/.well-known/oauth-protected-resource',r.getheader('WWW-Authenticate'))
            self.assertEqual(r.read(),b'')
        finally:conn.close()
        status,_=self.request('HEAD','/mcp',headers={'Origin':'https://foreign.invalid'})
        self.assertEqual(status,403)

    def test_google_discovery_requires_auth_before_body_parsing(self):
        conn=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=5)
        try:
            conn.request('POST','/mcp',b'',{'User-Agent':'Google'})
            r=conn.getresponse()
            self.assertEqual(r.status,401)
            self.assertIn('/.well-known/oauth-protected-resource/mcp',r.getheader('WWW-Authenticate'))
            self.assertEqual(r.read(),b'')
        finally:conn.close()
        for method in ('GET','HEAD'):
            self.assertEqual(self.request(method,'/mcp',headers={'User-Agent':'Google'})[0],401)
        status,_=self.request('POST','/mcp',{'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'run_probe','arguments':{}}},{'User-Agent':'Google'})
        self.assertEqual(status,401)
        self.assertEqual(self.s.completed,0)
        token=m.secret()
        self.s.tokens[m.digest(token)]={'exp':time.monotonic()+30,'resource':self.s.resource,'scope':m.SCOPE}
        self.assertIn('result',self.rpc('initialize',{'protocolVersion':'2025-11-25'},{'User-Agent':'Google','Authorization':'Bearer '+token}))
        self.assertEqual(self.request('POST','/mcp',{'jsonrpc':'2.0','id':1,'method':'initialize'},{'User-Agent':'Google','Origin':'https://foreign.invalid'})[0],403)

    def test_authenticated_google_chunked_initialize_and_discovery(self):
        token=m.secret()
        self.s.tokens[m.digest(token)]={'exp':time.monotonic()+30,'resource':self.s.resource,'scope':m.SCOPE}
        headers={'User-Agent':'Google','Authorization':'Bearer '+token,'Content-Type':'application/json; charset=utf-8'}
        for method,params,expected in [('initialize',{'protocolVersion':'2025-11-25'},200),('notifications/initialized',{},202),('tools/list',{},200)]:
            msg={'jsonrpc':'2.0','method':method,'params':params}
            if not method.startswith('notifications/'):msg['id']=1
            raw=json.dumps(msg).encode()
            conn=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=5)
            try:
                conn.request('POST','/mcp',[raw[:7],raw[7:]],headers,encode_chunked=True)
                res=conn.getresponse();body=res.read()
                self.assertEqual(res.status,expected)
                if expected==200:self.assertIn('result',json.loads(body))
            finally:conn.close()

    def test_chunked_transport_rejects_ambiguous_and_malformed_framing(self):
        token=m.secret()
        self.s.tokens[m.digest(token)]={'exp':time.monotonic()+30,'resource':self.s.resource,'scope':m.SCOPE}
        base={'Authorization':'Bearer '+token,'Content-Type':'application/json','Transfer-Encoding':'chunked'}
        cases=[('/mcp',b'0\r\n\r\n',{}),('/mcp',b'4001\r\n',{}),
               ('/mcp',b'1\r\nx!!0\r\n\r\n',{}),
               ('/mcp',b'1\r\nx\r\n0\r\n\r\n',{'Content-Length':'11'}),
               ('/mcp',b'1\r\nx\r\n0\r\n\r\n',{'Transfer-Encoding':'gzip, chunked'}),
               ('/register',b'2\r\n{}\r\n0\r\n\r\n',{}),
               ('/mcp',b'1\r\nx\r\n'*129+b'0\r\n\r\n',{})]
        for path,body,extra in cases:
            with self.subTest(path=path,extra=extra):
                conn=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=5)
                try:
                    conn.request('POST',path,body,{**base,**extra})
                    res=conn.getresponse();res.read()
                    self.assertEqual(res.status,400)
                finally:conn.close()
        self.assertEqual(self.s.completed,0)

    def test_public_icon(self):
        status, data = self.request("GET", "/icon.png")
        self.assertEqual(status, 200)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")

    def test_unauthenticated_diagnostic_blocked(self):
        r = self.rpc("tools/call", {"name":"run_probe","arguments":{}})
        self.assertTrue(r["result"]["isError"])
        self.assertEqual(self.s.completed, 0)

    def test_authenticated_fixed_probe(self):
        token = m.secret()
        self.s.tokens[m.digest(token)] = {"exp":time.monotonic()+30, "resource":self.s.resource, "scope":m.SCOPE}
        hdr = {"Authorization":"Bearer "+token}
        r = self.rpc("tools/call", {"name":"run_probe","arguments":{}}, hdr)
        self.assertFalse(r["result"]["isError"])
        data = json.loads(r["result"]["content"][0]["text"])
        self.assertEqual(data["exit_code"], 0)
        self.assertEqual(data["stdout"], m.MARKER)
        r = self.rpc("tools/call", {"name":"verify_probe","arguments":{"marker":m.MARKER}}, hdr)
        data = json.loads(r["result"]["content"][0]["text"])
        self.assertEqual(data["exit_code"], 0)
        self.assertEqual(data["stdout"].strip(), hashlib.sha256(m.MARKER.encode()).hexdigest())

    def test_foreign_origin(self):
        status, _ = self.request("POST", "/mcp", {"jsonrpc":"2.0","id":1,"method":"initialize"}, {"Origin":"https://foreign.invalid"})
        self.assertEqual(status, 403)

    def test_diagnostic_schema_matches_platform(self):
        command_tool = next(t for t in m.TOOLS if t["name"] == "execute_command")
        self.assertEqual(set(command_tool["inputSchema"]["properties"]["command"]["enum"]), set(m.COMMANDS))

    def test_review_is_default(self):
        self.assertFalse(m.full_access_active(self.s))

    def test_recover_after_lost_submission_response(self):
        # Simulate a transport loss after dispatch, before the client receives
        # its job ID. Reconnect using a new HTTP connection to the same bridge.
        token=m.secret()
        self.s.tokens[m.digest(token)]={"exp":time.monotonic()+30,"resource":self.s.resource,"scope":m.SCOPE}
        self.s.full_until=time.monotonic()+25
        self.s.bridge_instance='a'*24
        hdr={"Authorization":"Bearer "+token}
        args={"argv":[sys.executable,"-I","-u","-c","print('recovery-marker')"],
              "cwd":tempfile.gettempdir(),"reason":"synthetic recovery test","request_id":"lost-submit-001","expected_bridge_instance":"a"*24}
        real_send=m.Handler.send
        dropped=threading.Event()
        def lose_response(handler,status,obj=None,headers=None,page=False):
            if not dropped.is_set() and status==200 and isinstance(obj,dict) and "result" in obj:
                dropped.set()
                handler.close_connection=True
                try: handler.connection.shutdown(socket.SHUT_RDWR)
                except OSError: pass
                raise ConnectionAbortedError("synthetic response disconnect")
            return real_send(handler,status,obj,headers,page)
        with patch.object(m.Handler,"send",lose_response):
            with self.assertRaises((http.client.RemoteDisconnected,ConnectionResetError,ConnectionAbortedError,BrokenPipeError)):
                self.rpc("tools/call",{"name":"request_command","arguments":args},hdr)
        self.assertTrue(dropped.is_set())
        def call(name,arguments):
            result=self.rpc("tools/call",{"name":name,"arguments":arguments},hdr)["result"]
            self.assertFalse(result["isError"],result)
            return json.loads(result["content"][0]["text"])
        self.assertEqual(self.rpc("ping",headers=hdr)["result"],{})
        lookup=call("list_commands",{"request_id":"lost-submit-001"})
        self.assertEqual(lookup["bridge_instance"],"a"*24)
        jobs=lookup["jobs"]
        self.assertEqual(len(jobs),1)
        self.assertEqual(call("list_commands",{"request_id":"not-found-001"})["jobs"],[])
        jid=jobs[0]["id"]
        replay=call("request_command",args)
        self.assertEqual(replay["id"],jid)
        self.assertTrue(replay["deduplicated"])
        self.assertEqual(replay["bridge_instance"],"a"*24)
        end=time.monotonic()+10
        while time.monotonic()<end:
            result=call("command_status",{"id":jid})
            if result["status"] not in m.ACTIVE_STATES: break
            time.sleep(.05)
        self.assertEqual(result["status"],"success")
        self.assertEqual(result["stdout"].strip(),"recovery-marker")
        self.assertEqual(len(self.s.jobs),1)
        rejected=self.rpc("tools/call",{"name":"request_command","arguments":{**args,"expected_bridge_instance":"b"*24}},hdr)["result"]
        self.assertTrue(rejected["isError"])
        self.assertEqual(len(self.s.jobs),1)
        self.s.tokens[m.digest(token)]["exp"]=time.monotonic()-1
        blocked=self.rpc("tools/call",{"name":"command_status","arguments":{"id":jid}},hdr)["result"]
        self.assertTrue(blocked["isError"])
        self.assertFalse(m.full_access_active(self.s))


    def test_local_share_grants_and_provider_image_content(self):
        token=m.secret()
        self.s.tokens[m.digest(token)]={"exp":time.monotonic()+30,"resource":self.s.resource,"scope":m.SCOPE,"client_id":"fixture-client"}
        hdr={"Authorization":"Bearer "+token}
        fixture=m.ICON_PNG
        import base64
        payload={"name":"fixture.png","mime":"image/png","data":base64.b64encode(fixture).decode("ascii"),"confirm":"Share this file"}
        # The public MCP listener cannot create local shares.
        status,_=self.request("POST","/share-file",None,hdr)
        self.assertEqual(status,404)
        ui=HTTPServer(("127.0.0.1",0),m.Dashboard)
        ui.mcp=self.s
        self.s.ui_nonce="local-fixture"
        worker=threading.Thread(target=ui.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        worker.start()
        self.addCleanup(ui.server_close)
        self.addCleanup(worker.join,2)
        self.addCleanup(ui.shutdown)
        def local(path,payload,nonce="local-fixture"):
            conn=http.client.HTTPConnection("127.0.0.1",ui.server_port,timeout=5)
            try:
                conn.request("POST",path,json.dumps(payload),{"Content-Type":"application/json","Origin":"http://127.0.0.1:"+str(ui.server_port),"X-Local-Nonce":nonce})
                r=conn.getresponse()
                return r.status,r.read()
            finally:conn.close()
        def call(name,args,headers=hdr):
            return self.rpc("tools/call",{"name":name,"arguments":args},headers)["result"]
        self.assertEqual(local("/share-file",{"confirm":"no"},"bad-nonce")[0],403)
        self.assertEqual(local("/share-file",{**payload,"confirm":"no"})[0],409)
        self.assertEqual(local("/share-file",{**payload,"name":"../private.png"})[0],409)
        self.assertEqual(json.loads(call("list_shared_files",{})["content"][0]["text"])["files"],[])
        status,body=local("/share-file",payload)
        self.assertEqual(status,201)
        sid=json.loads(body)["id"]
        self.assertEqual(json.loads(call("list_shared_files",{})["content"][0]["text"])["files"][0]["id"],sid)
        result=call("read_shared_file",{"id":sid})
        self.assertFalse(result["isError"])
        self.assertEqual(result["content"][1],{"type":"image","mimeType":"image/png","data":payload["data"]})
        self.assertTrue(call("read_shared_file",{"id":sid},{})["isError"])
        # A different OAuth principal cannot access a grant.
        self.s.tokens[m.digest(token)]["client_id"]="other-client"
        self.assertTrue(call("read_shared_file",{"id":sid})["isError"])
        self.s.tokens[m.digest(token)]["client_id"]="fixture-client"
        self.assertEqual(local("/revoke-share",{"id":sid})[0],204)
        self.assertTrue(call("read_shared_file",{"id":sid})["isError"])

    def test_share_size_expiry_and_text_resource(self):
        import base64
        self.s.tokens["fixture"]={"exp":time.monotonic()+30,"client_id":"fixture-client"}
        def payload(raw,name="fixture.txt",mime="text/plain"):
            return {"name":name,"mime":mime,"data":base64.b64encode(raw).decode("ascii"),"confirm":"Share this file"}
        with self.assertRaises(ValueError):m.share_file(self.s,payload(b"x"*(m.SHARE_LIMIT+1)))
        with self.assertRaises(ValueError):m.share_file(self.s,payload(b"not an image","bad.png","image/png"))
        sid=m.share_file(self.s,payload(b"hello"))["id"]
        self.assertEqual(m.read_shared_file(self.s,sid,"fixture-client")[1]["resource"]["text"],"hello")
        self.s.shares[sid]["expires"]=time.monotonic()-1
        self.assertEqual(m.shared_files(self.s,"fixture-client"),[])
        with self.assertRaises(ValueError):m.read_shared_file(self.s,sid,"fixture-client")

    def test_portable_manual_share_chunk_integrity_and_revocation(self):
        import base64,hashlib
        self.s.tokens["fixture"]={"exp":time.monotonic()+30,"client_id":"fixture-client"}
        raw=b"portable-file"*100000
        payload={"name":"fixture.bin","mime":"application/octet-stream","data":base64.b64encode(raw).decode("ascii"),"confirm":"Share this file"}
        sid=m.share_file(self.s,payload)["id"]
        metadata=json.loads(m.read_shared_file(self.s,sid,"fixture-client")[0]["text"])
        self.assertTrue(metadata["chunked"])
        self.assertEqual(metadata["sha256"],hashlib.sha256(raw).hexdigest())
        offset=0;received=bytearray()
        while offset is not None:
            page=m.read_shared_file_chunk(self.s,sid,"fixture-client",offset)
            chunk=base64.b64decode(page["data"],validate=True)
            self.assertLessEqual(len(chunk),m.CHUNK_BYTES)
            self.assertEqual(hashlib.sha256(chunk).hexdigest(),page["sha256"])
            self.assertEqual(page["file_sha256"],metadata["sha256"])
            received.extend(chunk);offset=page["next_offset"]
        self.assertEqual(received,raw)
        for bad in (-1,True,len(raw)):
            with self.assertRaises(ValueError):m.read_shared_file_chunk(self.s,sid,"fixture-client",bad)
        with self.assertRaises(ValueError):m.read_shared_file_chunk(self.s,sid,"other-client")
        m.revoke_share(self.s,sid)
        with self.assertRaises(ValueError):m.read_shared_file_chunk(self.s,sid,"fixture-client")

    def test_provider_discovery_is_truthful(self):
        init=self.rpc("initialize",{"protocolVersion":"2025-11-25"})["result"]
        self.assertIn("get_capabilities",init["instructions"])
        names={t["name"] for t in self.rpc("tools/list")["result"]["tools"]}
        self.assertTrue({"get_capabilities","create_workspace","list_workspaces","list_shared_files","read_shared_file"}<=names)
        self.assertTrue(self.rpc("tools/call",{"name":"get_capabilities","arguments":{}})["result"]["isError"])

    def test_share_rejects_ambiguous_active_principals(self):
        import base64
        self.s.tokens['one']={'exp':time.monotonic()+30,'client_id':'fixture-client'}
        self.s.tokens['unknown']={'exp':time.monotonic()+30}
        self.assertIsNone(m.active_principal(self.s))
        with self.assertRaises(ValueError):
            m.share_file(self.s,{'name':'fixture.txt','mime':'text/plain',
                'data':base64.b64encode(b'hello').decode(),'confirm':'Share this file'})
        self.s.tokens.pop('unknown')
        self.assertEqual(m.active_principal(self.s),'fixture-client')


    @unittest.skipUnless(sys.platform!="win32","POSIX private history")
    def test_local_history_opt_in_and_recovery_over_http(self):
        from pathlib import Path
        from prototype.job_archive import JobArchive
        root=Path(tempfile.mkdtemp(prefix="archive-test-"))
        import shutil
        self.addCleanup(shutil.rmtree,root)
        ui=HTTPServer(("127.0.0.1",0),m.Dashboard)
        ui.mcp=self.s;self.s.ui_nonce="local-history-nonce"
        worker=threading.Thread(target=ui.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        worker.start()
        self.addCleanup(ui.server_close)
        self.addCleanup(worker.join,2)
        self.addCleanup(ui.shutdown)
        def close_archive():
            archive=getattr(self.s,"job_archive",None)
            if archive: archive.close()
        self.addCleanup(close_archive)
        token=m.secret()
        self.s.tokens[m.digest(token)]={"exp":time.monotonic()+30,"resource":self.s.resource,"scope":m.SCOPE,"client_id":"fixture-client"}
        hdr={"Authorization":"Bearer "+token}
        def call(name,args,headers=hdr):
            return self.rpc("tools/call",{"name":name,"arguments":args},headers)["result"]
        def local(payload,nonce="local-history-nonce"):
            conn=http.client.HTTPConnection("127.0.0.1",ui.server_port,timeout=5)
            try:
                conn.request("POST","/job-history",json.dumps(payload),{"Content-Type":"application/json","Origin":"http://127.0.0.1:"+str(ui.server_port),"X-Local-Nonce":nonce})
                r=conn.getresponse();r.read();return r.status
            finally:conn.close()
        payload={"action":"enable","confirm":"I understand"}
        self.assertTrue(call("list_saved_jobs",{})["isError"])
        self.assertEqual(local(payload,"bad"),403)
        self.assertEqual(local({"action":"enable","confirm":"no"}),409)
        with patch.object(m,"JobArchive",side_effect=lambda resource:JobArchive(resource,root)):
            self.assertEqual(local(payload),204)
        self.s.full_until=time.monotonic()+20
        args={"argv":[sys.executable,"-I","-c","print('durable-marker')"],"cwd":tempfile.gettempdir(),"reason":"synthetic archive test","request_id":"durable-key-1"}
        result=call("request_command",args)
        self.assertFalse(result["isError"],result)
        jid=json.loads(result["content"][0]["text"])["id"]
        end=time.monotonic()+10
        while time.monotonic()<end:
            status=json.loads(call("command_status",{"id":jid})["content"][0]["text"])
            if status["status"] not in m.ACTIVE_STATES:break
            time.sleep(.05)
        self.assertEqual(status["status"],"success")
        with self.s.jobs_lock:
            self.s.job_archive.close()
            self.s.job_archive=JobArchive.open_if_enabled(self.s.resource,root)
            self.s.jobs={};self.s.request_ids={};self.s.archive_owners={};self.s.full_until=0
        self.assertTrue(call("command_status",{"id":jid})["isError"])
        lookup=call("list_saved_jobs",{"request_id":"durable-key-1","workspace_id":"default"})
        self.assertFalse(lookup["isError"],lookup)
        self.assertEqual(json.loads(lookup["content"][0]["text"])["jobs"][0]["id"],jid)
        saved=call("read_saved_job",{"id":jid})
        self.assertFalse(saved["isError"],saved)
        self.assertEqual(json.loads(saved["content"][0]["text"])["stdout"].strip(),"durable-marker")
        self.assertTrue(call("request_command",args)["isError"])
        self.assertEqual(self.s.jobs,{})
        self.s.tokens[m.digest(token)]["client_id"]="other-client"
        self.assertTrue(call("read_saved_job",{"id":jid})["isError"])
        self.assertEqual(json.loads(call("list_saved_jobs",{"request_id":"durable-key-1"})["content"][0]["text"])["jobs"],[])
        self.s.tokens[m.digest(token)]["client_id"]="fixture-client"
        self.assertEqual(local({"action":"disable","confirm":"I understand"}),204)
        self.assertTrue(call("read_saved_job",{"id":jid})["isError"])
        self.assertIsNone(JobArchive.open_if_enabled(self.s.resource,root))


    def test_device_file_and_screen_local_grants(self):
        import base64
        import os
        from prototype.file_scopes import supported
        token=m.secret()
        self.s.tokens[m.digest(token)]={"exp":time.monotonic()+30,"resource":self.s.resource,"scope":m.SCOPE,"client_id":"fixture-client"}
        hdr={"Authorization":"Bearer "+token}
        self.s.full_until=time.monotonic()+20
        ui=HTTPServer(("127.0.0.1",0),m.Dashboard)
        ui.mcp=self.s;self.s.ui_nonce="device-fixture"
        worker=threading.Thread(target=ui.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        worker.start()
        self.addCleanup(ui.server_close)
        self.addCleanup(worker.join,2)
        self.addCleanup(ui.shutdown)
        def local(path,payload,nonce="device-fixture"):
            conn=http.client.HTTPConnection("127.0.0.1",ui.server_port,timeout=5)
            try:
                conn.request("POST",path,json.dumps(payload),{"Content-Type":"application/json","Origin":"http://127.0.0.1:"+str(ui.server_port),"X-Local-Nonce":nonce})
                r=conn.getresponse();return r.status,r.read()
            finally:conn.close()
        def call(name,args,headers=hdr):
            return self.rpc("tools/call",{"name":name,"arguments":args},headers)["result"]
        def result(name,args):
            r=call(name,args)
            self.assertFalse(r["isError"],r)
            return json.loads(r["content"][0]["text"])
        req={"workspace_id":"default","reason":"Synthetic screenshot request"}
        self.assertTrue(call("request_screenshot",req)["isError"])
        self.assertEqual(self.request("POST","/screen-grant",None,hdr)[0],404)
        self.assertEqual(local("/screen-claim",{})[0],200)
        permission={"workspace_id":"default","minutes":None,"max_bytes":10*1024*1024,"output":"eDP-1","confirm":"Allow screen capture"}
        self.assertEqual(local("/screen-grant",permission,"bad-nonce")[0],403)
        self.assertEqual(local("/screen-grant",{**permission,"confirm":"no"})[0],409)
        self.assertEqual(local("/screen-grant",permission)[0],204)
        self.assertEqual(result("get_capabilities",{})["screen_access"]["grant"]["workspace_id"],"default")
        sid=result("request_screenshot",req)["id"]
        status,raw=local("/screen-claim",{})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)["job"]["id"],sid)
        self.assertEqual(json.loads(raw)["job"]["output"],"eDP-1")
        self.assertEqual(json.loads(raw)["job"]["max_bytes"],10*1024*1024)
        self.assertFalse(json.loads(local("/screen-claim",{"id":"not-this-job"})[1])["active"])
        self.assertEqual(local("/screen-claim",{"id":sid},"bad-nonce")[0],403)
        self.assertTrue(json.loads(local("/screen-claim",{"id":sid})[1])["active"])
        image=base64.b64encode(b'\xff\xd8\xffsynthetic-jpeg\xff\xd9').decode()
        self.assertEqual(local("/screen-result",{"id":sid,"data":image})[0],204)
        r=call("screenshot_status",{"workspace_id":"default","id":sid})
        self.assertEqual(r["content"][1],{"type":"image","mimeType":"image/jpeg","data":image})
        self.assertTrue(call("screenshot_status",{"workspace_id":"other","id":sid})["isError"])
        self.assertEqual(local("/screen-revoke",{})[0],204)
        self.assertTrue(call("screenshot_status",{"workspace_id":"default","id":sid})["isError"])
        self.assertFalse(json.loads(local("/screen-claim",{"id":sid})[1])["active"])
        self.assertEqual(local("/screen-grant",{**permission,"region":True})[0],409)
        self.assertEqual(local("/screen-grant",{**permission,"output":None,"region":True})[0],204)
        region_req=result("request_screenshot",req)
        region_id=region_req["id"]
        self.assertEqual(region_req["status"],"awaiting selection")
        self.assertIsNone(json.loads(local("/screen-claim",{})[1])["job"])
        select={"id":region_id,"decision":"select"}
        self.assertEqual(self.request("POST","/screen-selection",None,hdr)[0],404)
        self.assertEqual(local("/screen-selection",select,"bad-nonce")[0],403)
        self.assertEqual(local("/screen-selection",{**select,"id":"other"})[0],409)
        self.assertEqual(local("/screen-selection",select)[0],204)
        self.assertTrue(json.loads(local("/screen-claim",{})[1])["job"]["region"])
        self.assertTrue(json.loads(local("/screen-claim",{"id":region_id})[1])["active"])
        self.assertEqual(local("/screen-revoke",{})[0],204)
        self.assertEqual(local("/screen-result",{"id":region_id,"data":image})[0],409)
        self.assertEqual(result("list_file_scopes",{})["scopes"],[])
        if supported():
            with tempfile.TemporaryDirectory() as tmp:
                project=Path(tmp).resolve()/"project";project.mkdir()
                (project/"fixture.txt").write_text("scope marker")
                grant={"workspace_id":"default","path":"*","minutes":5,"confirm":"Grant full file access"}
                self.assertEqual(local("/grant-file-scope",grant,"bad-nonce")[0],403)
                self.assertEqual(local("/grant-file-scope",{**grant,"confirm":"Grant read access"})[0],409)
                self.assertTrue(call("read_workspace_file",{"workspace_id":"default","scope_id":"invalid","path":str(project/"fixture.txt")})["isError"])
                self.assertEqual(local("/grant-file-scope",{**grant,"max_bytes":101*1024*1024})[0],409)
                self.assertEqual(local("/grant-file-scope",{**grant,"minutes":None,"max_bytes":100*1024*1024})[0],204)
                scope=result("list_file_scopes",{})["scopes"][0]
                self.assertTrue(scope["full_access"])
                base={"workspace_id":"default","scope_id":scope["id"]}
                def file_path(name):return str(project/name)
                listing={**base,"path":str(project)}
                self.assertEqual(result("list_workspace_files",listing)["entries"][0]["name"],"fixture.txt")
                r=call("read_workspace_file",{**base,"path":file_path("fixture.txt")})
                self.assertFalse(r["isError"])
                self.assertEqual(r["content"][1]["resource"]["text"],"scope marker")
                (project/"large.bin").write_bytes(b'x'*(1024*1024+1))
                meta=result("read_workspace_file",{**base,"path":file_path("large.bin")})
                self.assertTrue(meta["chunked"])
                page=result("read_workspace_file_chunk",{**base,"path":file_path("large.bin")})
                self.assertEqual(base64.b64decode(page["data"]),b'x'*m.CHUNK_BYTES)
                self.assertEqual(page["next_offset"],m.CHUNK_BYTES)
                page2=result("read_workspace_file_chunk",{**base,"path":file_path("large.bin"),"offset":page["next_offset"],"version":page["version"]})
                self.assertEqual(page2["offset"],m.CHUNK_BYTES)
                self.assertTrue(call("read_workspace_file_chunk",{**base,"path":"../large.bin"})["isError"])
                self.assertTrue(call("read_workspace_file_chunk",{**base,"path":file_path("large.bin"),"offset":1})["isError"])
                self.assertTrue(call("read_workspace_file",{**base,"path":"../fixture.txt"})["isError"])
                self.assertTrue(call("read_workspace_file",{**base,"path":file_path("fixture.txt"),"workspace_id":"other"})["isError"])
                self.s.tokens[m.digest(token)]["client_id"]="different-client"
                self.assertTrue(call("read_workspace_file",{**base,"path":file_path("fixture.txt")})["isError"])
                self.s.tokens[m.digest(token)]["client_id"]="fixture-client"
                self.assertEqual(local("/revoke-file-scope",{"id":scope["id"]})[0],204)
                self.assertTrue(call("read_workspace_file",{**base,"path":file_path("fixture.txt")})["isError"])


if __name__ == "__main__":
    unittest.main()
