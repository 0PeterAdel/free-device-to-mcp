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

    def test_initialize_icon_version(self):
        new = self.rpc("initialize", {"protocolVersion":"2025-11-25"})["result"]
        self.assertEqual(new["serverInfo"]["version"], "0.3.3")
        self.assertEqual(new["serverInfo"]["icons"][0]["src"], self.s.base + "/icon.png")
        old = self.rpc("initialize", {"protocolVersion":"2025-06-18"})["result"]
        self.assertNotIn("icons", old["serverInfo"])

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
        hdr={"Authorization":"Bearer "+token}
        args={"argv":[sys.executable,"-I","-u","-c","print('recovery-marker')"],
              "cwd":tempfile.gettempdir(),"reason":"synthetic recovery test","request_id":"lost-submit-001"}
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
        jobs=call("list_commands",{})["jobs"]
        self.assertEqual(len(jobs),1)
        jid=jobs[0]["id"]
        replay=call("request_command",args)
        self.assertEqual(replay["id"],jid)
        self.assertTrue(replay["deduplicated"])
        end=time.monotonic()+10
        while time.monotonic()<end:
            result=call("command_status",{"id":jid})
            if result["status"] not in m.ACTIVE_STATES: break
            time.sleep(.05)
        self.assertEqual(result["status"],"success")
        self.assertEqual(result["stdout"].strip(),"recovery-marker")
        self.assertEqual(len(self.s.jobs),1)
        self.s.tokens[m.digest(token)]["exp"]=time.monotonic()-1
        blocked=self.rpc("tools/call",{"name":"command_status","arguments":{"id":jid}},hdr)["result"]
        self.assertTrue(blocked["isError"])
        self.assertFalse(m.full_access_active(self.s))


if __name__ == "__main__":
    unittest.main()
