"""Registration persistence and restart authorization regression."""
import hashlib
import http.client
import json
import os
from pathlib import Path
from http.server import HTTPServer
import tempfile
import threading
import time
from collections import deque
from urllib.parse import urlencode, urlsplit, parse_qs
import unittest

from prototype import free_device_to_mcp as m
from prototype.client_registry import ClientRegistry

@unittest.skipUnless(os.name=='posix','POSIX owner-only storage')
class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'clients'
        self.origin='https://fixture.ngrok-free.dev'
        self.cid=m.secret()
        self.record={'redirect_uris':[m.REDIRECT],'method':'client_secret_post',
            'secret':m.digest('fixture-secret'),'grants':['authorization_code','refresh_token']}

    def test_private_roundtrip_and_origin_isolation(self):
        reg=ClientRegistry(self.origin,self.root)
        reg.remember(self.cid,self.record)
        self.assertEqual(reg.path.stat().st_mode&0o777,0o600)
        self.assertEqual(ClientRegistry(self.origin,self.root).clients,{self.cid:self.record})
        self.assertFalse(ClientRegistry('https://different.ngrok-free.dev',self.root).clients)
        self.assertNotIn('fixture-secret',reg.path.read_text())
        self.assertNotIn('refresh_token":',reg.path.read_text())

    def test_gemini_callback_roundtrip_and_rejection(self):
        reg=ClientRegistry(self.origin,self.root)
        for host in ("oauth-redirect", "oauth-redirect-test", "oauth-redirect-sandbox"):
            for path in ("r", "a"):
                uri=f"https://{host}.googleusercontent.com/{path}/fixture-app"
                self.assertTrue(m.redirect_ok(uri))
                self.assertIsNone(m.registration_error({"redirect_uris":[uri]}))
                record={**self.record,"redirect_uris":[uri]}
                reg.remember(self.cid,record)
                self.assertEqual(ClientRegistry(self.origin,self.root).clients[self.cid],record)
        for uri in ("https://oauth-redirect.googleusercontent.com.evil.invalid/r/app",
                    "http://oauth-redirect.googleusercontent.com/r/app",
                    "https://oauth-redirect.googleusercontent.com/r/app?next=evil",
                    "https://oauth-redirect.googleusercontent.com/r/../app",
                    "https://oauth-redirect.googleusercontent.com@evil.invalid/r/app",
                    "https://oauth-redirect.googleusercontent.com/other/app"):
            self.assertFalse(m.redirect_ok(uri))
            self.assertEqual(m.registration_error({"redirect_uris":[uri]}),"redirect_uris")
            with self.assertRaises(ValueError):
                reg.remember(self.cid,{**self.record,"redirect_uris":[uri]})

    def test_gemini_six_callback_registration_roundtrip(self):
        uris=['https://'+host+'.googleusercontent.com/'+kind+'/fixture' for host in ('oauth-redirect','oauth-redirect-test','oauth-redirect-sandbox') for kind in ('r','a')]
        self.assertIsNone(m.registration_error({'redirect_uris':uris}))
        reg=ClientRegistry(self.origin,self.root)
        record={**self.record,'redirect_uris':uris}
        reg.remember(self.cid,record)
        self.assertEqual(ClientRegistry(self.origin,self.root).clients[self.cid],record)
        self.assertEqual(m.registration_error({'redirect_uris':uris+[m.REDIRECT]}),'redirect_uris')
        self.assertEqual(m.registration_error({'redirect_uris':uris[:-1]+[m.REDIRECT]}),'redirect_uris')
        with self.assertRaises(ValueError):reg.remember(self.cid,{**record,'redirect_uris':uris[:-1]+[m.REDIRECT]})

    def test_claude_callback_roundtrip_and_rejection(self):
        from prototype.client_registry import redirect_provider
        uri='https://claude.ai/api/mcp/auth_callback'
        self.assertEqual(redirect_provider(uri),'claude')
        self.assertIsNone(m.registration_error({'redirect_uris':[uri]}))
        reg=ClientRegistry(self.origin,self.root)
        record={**self.record,'redirect_uris':[uri]}
        reg.remember(self.cid,record)
        self.assertEqual(ClientRegistry(self.origin,self.root).clients[self.cid],record)
        for bad in (uri+'?next=evil',uri+'/',uri+'#fragment',
                    'https://claude.ai.evil.invalid/api/mcp/auth_callback',
                    'http://claude.ai/api/mcp/auth_callback',
                    'https://claude.ai@evil.invalid/api/mcp/auth_callback'):
            self.assertIsNone(redirect_provider(bad))
            self.assertEqual(m.registration_error({'redirect_uris':[bad]}),'redirect_uris')

    def test_claude_reconnect_fresh_pair_and_pkce(self):
        self.record={**self.record,'redirect_uris':['https://claude.ai/api/mcp/auth_callback']}
        self.test_reconnect_fresh_pair_and_pkce()

    def test_invalid_storage_rejected(self):
        reg=ClientRegistry(self.origin,self.root)
        with self.assertRaises(ValueError):
            reg.remember(self.cid,{**self.record,'redirect_uris':['https://foreign.invalid']})
        reg.remember(self.cid,self.record)
        reg.path.chmod(0o644)
        with self.assertRaises(ValueError): ClientRegistry(self.origin,self.root)
        reg.path.unlink()
        reg.path.symlink_to(self.root/'missing')
        with self.assertRaises(OSError): ClientRegistry(self.origin,self.root)

    def test_gemini_reconnect_fresh_pair_and_pkce(self):
        self.record={**self.record,'redirect_uris':['https://oauth-redirect.googleusercontent.com/r/fixture-app']}
        self.test_reconnect_fresh_pair_and_pkce()

    def test_reconnect_fresh_pair_and_pkce(self):
        redirect=self.record['redirect_uris'][0]
        reg=ClientRegistry(self.origin,self.root)
        reg.remember(self.cid,self.record)
        server=HTTPServer(('127.0.0.1',0),m.Handler)
        self.addCleanup(server.server_close)
        server.base=self.origin;server.resource=self.origin+'/mcp'
        server.client_registry=ClientRegistry(self.origin,self.root)
        server.clients=server.client_registry.clients.copy()
        server.pending={};server.codes={};server.tokens={};server.refresh={}
        server.pair_used=False;server.pair_hash=m.digest('fixture-pair')
        server.deadline=time.monotonic()+60;server.audit_lock=threading.Lock()
        server.audit=deque();server.audit_seq=0;server.completed=0
        server.jobs_lock=threading.Lock()
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.05},daemon=True)
        thread.start();self.addCleanup(thread.join,2);self.addCleanup(server.shutdown)
        def req(method,path,body=None):
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            try:
                conn.request(method,path,body,{'Content-Type':'application/x-www-form-urlencoded'} if body is not None else {})
                r=conn.getresponse()
                return r.status,dict(r.getheaders()),r.read().decode()
            finally:conn.close()
        verifier='v'*43
        query=dict(client_id=self.cid,redirect_uri=redirect,response_type='code',
            resource=server.resource,scope=m.SCOPE,code_challenge_method='S256',
            code_challenge=m.challenge(verifier),state='fixture-state')
        status,_,body=req('GET','/authorize?'+urlencode({**query,'client_id':'unknown'}))
        self.assertEqual(status,400);self.assertIn('Connection needs setup',body)
        self.assertEqual(req('GET','/authorize?'+urlencode({**query,'redirect_uri':'https://foreign.invalid'}))[0],400)
        status,_,page=req('GET','/authorize?'+urlencode(query))
        self.assertEqual(status,200)
        from prototype.client_registry import redirect_provider
        self.assertIn({'chatgpt':'ChatGPT','claude':'Claude','gemini':'Gemini'}[redirect_provider(redirect)],page)
        nonce=next(iter(server.pending))
        status,headers,body=req('POST','/approve',urlencode(dict(nonce=nonce,pair='fixture-pair')))
        if redirect_provider(redirect)=='gemini':
            import html,re
            self.assertEqual(status,200)
            self.assertEqual(headers['Referrer-Policy'],'no-referrer')
            self.assertEqual(headers['Cache-Control'],'no-store')
            self.assertIn("form-action 'self'",headers['Content-Security-Policy'])
            self.assertIn('http-equiv="refresh"',body)
            target=html.unescape(re.search(r'id="oauth-continue" href="([^"]+)"',body).group(1))
            self.assertNotIn('Location',headers)
        else:
            self.assertEqual(status,303)
            target=headers['Location']
        query=parse_qs(urlsplit(target).query)
        self.assertEqual(query['state'],['fixture-state'])
        self.assertEqual(query['iss'],[server.base])
        self.assertEqual(target.split('?')[0],redirect)
        code=query['code'][0]
        token=dict(grant_type='authorization_code',client_id=self.cid,client_secret='fixture-secret',
            code=code,redirect_uri=redirect,resource=server.resource,code_verifier=verifier)
        self.assertEqual(req('POST','/token',urlencode({**token,'code_verifier':'x'*43}))[0],400)
        status,_,body=req('POST','/token',urlencode(token))
        self.assertEqual(status,200)
        credentials=json.loads(body)
        self.assertTrue(credentials['access_token'])
        self.assertEqual(m.active_provider(server),redirect_provider(redirect))
        self.assertEqual(req('POST','/token',urlencode(token))[0],400)
        stored=reg.path.read_text()
        self.assertNotIn(credentials['access_token'],stored)
        self.assertNotIn(credentials['refresh_token'],stored)

class GlassThemeTests(unittest.TestCase):
    def test_glass_dark_assets(self):
        self.assertIn('Glass Dark',m.DASHBOARD_HTML)
        self.assertIn('--glass-edge',m.DASHBOARD_CSS)
        self.assertIn('radial-gradient',m.AUTH_CSS)
