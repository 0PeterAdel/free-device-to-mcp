import http.client
from http.server import HTTPServer
import json
import threading
import time
from types import SimpleNamespace
from collections import deque
import unittest

import start
from prototype import free_device_to_mcp as m

class LauncherTests(unittest.TestCase):
    def test_only_matching_https_tunnel(self):
        origin="https://fixture.ngrok-free.dev"
        good={"public_url":origin,"config":{"addr":"http://127.0.0.1:8769"}}
        self.assertEqual(start.matching_origins([good]),{origin})
        for addr in ("http://127.0.0.1:8770","http://0.0.0.0:8769","http://example.com:8769"):
            self.assertEqual(start.matching_origins([{**good,"config":{"addr":addr}}]),set())
        self.assertEqual(start.matching_origins([{"public_url":"https://unrelated.com","config":good["config"]}]),set())

class SessionTests(unittest.TestCase):
    def setUp(self):
        self.state=SimpleNamespace(deadline=time.monotonic()+60,full_until=time.monotonic()+30,ui_nonce='test-nonce',jobs_lock=threading.Lock(),audit_lock=threading.Lock(),audit=deque(),audit_seq=0,tokens={'test':{'exp':time.monotonic()+50}})
        self.http=HTTPServer(('127.0.0.1',0),m.Dashboard)
        self.http.mcp=self.state
        self.thread=threading.Thread(target=self.http.serve_forever,kwargs={'poll_interval':0.05},daemon=True)
        self.thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.thread.join,2)
        self.addCleanup(self.http.shutdown)

    def post(self,minutes,nonce='test-nonce',origin=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
        try:
            conn.request('POST','/session-duration',json.dumps({'minutes':minutes}),{'Content-Type':'application/json','Origin':origin or 'http://127.0.0.1:'+str(self.http.server_port),'X-Local-Nonce':nonce})
            r=conn.getresponse()
            status=r.status
            r.read()
            return status
        finally:
            conn.close()

    def test_adjust_resets_full_without_extending_token(self):
        old=self.state.tokens['test']['exp']
        self.assertEqual(self.post(120),204)
        self.assertGreater(self.state.deadline-time.monotonic(),7195)
        self.assertEqual(self.state.full_until,0)
        self.assertEqual(self.state.tokens['test']['exp'],old)

    def test_invalid_and_foreign_requests(self):
        old=self.state.deadline
        for value in (0,1441,True,'60',2.5):
            self.assertEqual(self.post(value),409)
        self.assertEqual(self.post(120,nonce='wrong'),403)
        self.assertEqual(self.post(120,origin='https://foreign.invalid'),403)
        self.assertEqual(self.state.deadline,old)

    def test_cannot_revive_expired_session(self):
        self.state.deadline=time.monotonic()-1
        self.assertEqual(self.post(60),409)
