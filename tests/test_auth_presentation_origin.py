"""Pairing presentation and explicit stable-origin contracts."""
import importlib.util
import http.client
from http.server import HTTPServer
from pathlib import Path
import threading
import time
from urllib.parse import urlencode
import unittest

SOURCE=Path(__file__).resolve().parents[1]/'prototype/free_device_to_mcp.py'
spec=importlib.util.spec_from_file_location('auth_runtime',SOURCE)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class OriginTests(unittest.TestCase):
    def test_ngrok_default_only(self):
        self.assertEqual(m.public_origin('https://device.ngrok-free.dev/'),'https://device.ngrok-free.dev')
        for origin in ('https://abc.trycloudflare.com','https://mcp.my-domain.com'):
            with self.assertRaises(ValueError):
                m.public_origin(origin)
        with self.assertRaises(ValueError):
            m.public_origin('https://device.ngrok-free.dev','quick')

    def test_stable(self):
        for url in ('https://device.ngrok-free.dev','https://device.ngrok.app'):
            self.assertEqual(m.public_origin(url,'stable'),url)

    def test_bad_origins(self):
        for url in ('http://device.com','https://user@device.com','https://device.com/mcp','https://device.com:443','https://device.com?x=1','https://device.com#x','https://127.0.0.1','https://localhost','https://a.local','https://abc.trycloudflare.com','https://-bad.com','https://bad..com','https://device.com//','https://device.ngrok-free.devdevice.ngrok-free.dev','https://sub.device.ngrok-free.dev','https://sub.device.ngrok-free.app','https://device.ngrok.appdevice.ngrok.app','https://device.ngrok.devdevice.ngrok.dev'):
            with self.subTest(url=url),self.assertRaises(ValueError):
                m.public_origin(url,'stable')

    def test_nonce_escaped(self):
        page=m.pairing_page('"><script>')
        self.assertIn('&quot;&gt;&lt;script&gt;',page)
        self.assertNotIn('<script>',page)
        self.assertIn('action="/approve"',page)

class PairingHttpTests(unittest.TestCase):
    def setUp(self):
        self.server=HTTPServer(('127.0.0.1',0),m.Handler)
        self.server.base='https://device.ngrok-free.dev'
        self.server.resource=self.server.base+'/mcp'
        self.server.clients={'client':{'redirect_uris':[m.REDIRECT]}}
        self.server.pending={}
        self.server.pair_used=False
        self.server.deadline=time.monotonic()+60
        self.worker=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':0.05},daemon=True)
        self.worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.worker.join,2)
        self.addCleanup(self.server.shutdown)

    def get(self,path):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            conn.request('GET',path)
            r=conn.getresponse()
            return r.status,dict(r.getheaders()),r.read().decode()
        finally:
            conn.close()

    def test_valid_pairing_page_and_css(self):
        query=urlencode(dict(client_id='client',redirect_uri=m.REDIRECT,response_type='code',resource=self.server.resource,scope=m.SCOPE,code_challenge_method='S256',code_challenge='a'*43,state='test-state'))
        status,headers,body=self.get('/authorize?'+query)
        self.assertEqual(status,200)
        self.assertIn("style-src 'self'",headers['Content-Security-Policy'])
        self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])
        self.assertIn('/auth.css',body)
        self.assertIn('name="nonce"',body)
        self.assertEqual(len(self.server.pending),1)
        status,headers,body=self.get('/auth.css')
        self.assertEqual(status,200)
        self.assertTrue(headers['Content-Type'].startswith('text/css'))
        self.assertIn('prefers-color-scheme:dark',body)

    def test_stable_metadata(self):
        import json
        status,_,body=self.get('/.well-known/oauth-authorization-server')
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['issuer'],self.server.base)
