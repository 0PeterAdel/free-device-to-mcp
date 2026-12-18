"""Multi-provider isolation tests for the shared endpoint."""
import unittest
import time
import threading
from collections import deque
from types import SimpleNamespace
from unittest.mock import patch
from prototype import free_device_to_mcp as m

class MultiProviderTests(unittest.TestCase):
    def setUp(self):
        self.s=SimpleNamespace(paired_providers={},workspace_owners={},clients={
            'a':{'redirect_uris':[m.REDIRECT]},
            'b':{'redirect_uris':['https://claude.ai/api/mcp/auth_callback']},
            'c':{'redirect_uris':['https://oauth-redirect.googleusercontent.com/r/example']}},
            tokens={},codes={},refresh={},deadline=time.monotonic()+60,
            jobs_lock=threading.Lock(),audit_lock=threading.Lock(),audit=deque(),
            audit_seq=0,completed=0,jobs={},resource='https://fixture.ngrok-free.dev/mcp',
            full_until=0,pair_used=False)
        self.handler=SimpleNamespace(server=self.s,send=lambda *args:None)
        self.handler.error=lambda *args: self.fail('unexpected token issuance error')

    def pair(self,cid):
        m.Handler.issue_token(self.handler,cid,False)

    def test_three_clients_one_code_and_separate_workspaces(self):
        for cid,provider in [('a','chatgpt'),('b','claude'),('c','gemini')]:
            self.assertTrue(m.pairing_available(self.s,provider,cid))
            self.pair(cid)
        self.assertEqual(m.connected_providers(self.s),['chatgpt','claude','gemini'])
        self.assertEqual(len(m.list_workspaces(self.s)['workspaces']),3)
        for cid in ('a','b','c'):
            self.assertEqual(len(m.list_workspaces(self.s,cid)['workspaces']),1)
            self.assertEqual(m.resolve_workspace(self.s,'default',cid),m.default_workspace(self.s,cid))
        self.assertFalse(m.pairing_available(self.s,'claude','another-client'))
        self.assertFalse(m.pairing_available(self.s,None,'another-client'))

    def test_jobs_and_request_ids_are_separate(self):
        import sys
        self.pair('a');self.pair('b')
        args={'argv':[sys.executable,'-c','print(1)'],'reason':'fixture','request_id':'fixture123'}
        x=m.queue_command(self.s,args,'a')
        y=m.queue_command(self.s,args,'b')
        self.assertNotEqual(x['id'],y['id'])
        self.assertEqual(m.list_commands(self.s,principal='a')['retained'],1)
        self.assertEqual(m.list_commands(self.s,principal='b')['retained'],1)
        with self.assertRaises(ValueError):m.job_status(self.s,x['id'],principal='b')
        with self.assertRaises(ValueError):m.cancel_command(self.s,x['id'],principal='b')
        with self.assertRaises(ValueError):m.queue_command(self.s,{**args,'workspace_id':x['workspace_id']},'b')
        self.assertEqual(m.job_status(self.s,x['id'],principal='a')['id'],x['id'])
        self.assertEqual(self.s.audit[-1]['provider'],'claude')
        for token in self.s.tokens.values():
            if token['client_id']=='a':token['exp']=0
        self.assertFalse(m.job_is_live(self.s,self.s.jobs[x['id']]))
        self.assertTrue(m.job_is_live(self.s,self.s.jobs[y['id']]))

    def test_new_provider_resets_full_access_and_pending_code_reservation(self):
        self.pair('a');self.s.full_until=time.monotonic()+45
        self.s.codes['fake']=({'redirect_uri':'https://claude.ai/api/mcp/auth_callback'},time.monotonic()+20)
        self.assertFalse(m.pairing_available(self.s,'claude','b'))
        self.s.codes.clear()
        self.pair('b')
        self.assertFalse(m.full_access_active(self.s))
        self.assertTrue(m.principal_is_active(self.s,'a'))
        self.assertTrue(m.principal_is_active(self.s,'b'))

    def test_pairing_screen_opt_in_is_not_inferred_from_full_access(self):
        screen=m.screen_access(self.s)
        screen.claim(None,'windows','a'*32)
        offer=screen.pairing_offer()
        page=m.pairing_page('nonce','chatgpt',False,True,offer)
        self.assertIn('name="screen_access" value="1">',page)
        self.assertNotIn('name="screen_access" value="1" checked',page)
        self.assertNotIn('name="screen_access"',m.pairing_page('nonce','chatgpt',False,True))
        m.Handler.issue_token(self.handler,'a',False,pairing_full_access=True)
        self.assertIsNone(screen.state(local=True)['grant'])
        m.Handler.issue_token(self.handler,'b',False,pairing_screen_offer=offer)
        self.assertIsNone(screen.state('a')['grant'])
        self.assertTrue(screen.state('b')['grant']['session'])
        self.assertEqual(screen.state('b')['grant']['workspace_id'],m.default_workspace(self.s,'b'))
        self.assertEqual(screen.state('b')['grant']['remaining_captures'],60)
        m.Handler.issue_token(self.handler,'c',False,pairing_screen_offer=offer)
        self.assertIsNone(screen.state('c')['grant'])

    def test_connection_states_are_independent_and_read_only(self):
        self.pair('a');self.pair('b');self.pair('c')
        self.s.clients['b']['grants']=['authorization_code','refresh_token']
        now=time.monotonic()
        for token in self.s.tokens.values():
            if token['client_id'] in ('b','c'):token['exp']=now-1
        self.s.refresh['fixture']={'client_id':'b','exp':now+30,'access_key':'fixture'}
        before=(dict(self.s.tokens),dict(self.s.refresh),dict(self.s.paired_providers))
        self.assertEqual(m.provider_connection_states(self.s),{
            'chatgpt':'authorized','claude':'awaiting_refresh','gemini':'reauthorize'})
        self.assertEqual(before,(self.s.tokens,self.s.refresh,self.s.paired_providers))
        self.assertFalse(m.principal_is_active(self.s,'b'))
        self.s.refresh['fixture']['exp']=now-1
        self.assertEqual(m.provider_connection_states(self.s)['claude'],'reauthorize')
        self.s.deadline=now-1
        self.assertEqual(set(m.provider_connection_states(self.s).values()),{'bridge_expired'})

    def test_mixed_provider_callbacks_rejected(self):
        self.assertEqual(m.registration_error({'redirect_uris':[m.REDIRECT,'https://claude.ai/api/mcp/auth_callback']}),'redirect_uris')

    def test_provider_activity_tabs(self):
        for provider in ('chatgpt','claude','gemini'):
            self.assertIn('data-provider="'+provider+'"',m.DASHBOARD_HTML)
        self.assertIn('activityProvider',m.DASHBOARD_JS)


class MultiProviderHTTPTests(unittest.TestCase):
    def test_shared_pair_code_and_three_live_oauth_clients(self):
        import http.client
        import json
        from http.server import HTTPServer
        from urllib.parse import urlencode, urlsplit, parse_qs
        server=HTTPServer(('127.0.0.1',0),m.Handler)
        server.base='https://fixture.ngrok-free.dev'
        server.resource=server.base+'/mcp'
        server.paired_providers={};server.workspace_owners={}
        server.clients={};server.pending={};server.codes={};server.tokens={};server.refresh={}
        server.pair_used=False;server.pair_hash=m.digest('shared-fixture-code')
        server.deadline=time.monotonic()+60;server.audit_lock=threading.Lock()
        server.jobs_lock=threading.Lock();server.jobs={};server.full_until=0
        server.audit=deque();server.audit_seq=0;server.completed=0
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True)
        thread.start()
        self.addCleanup(server.server_close);self.addCleanup(thread.join,2);self.addCleanup(server.shutdown)
        def req(method,path,payload=None,token=None,form=False):
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            headers={}
            if payload is not None:
                headers['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
                payload=urlencode(payload) if form else json.dumps(payload)
            if token: headers['Authorization']='Bearer '+token
            try:
                conn.request(method,path,payload,headers)
                r=conn.getresponse()
                return r.status,dict(r.getheaders()),r.read().decode()
            finally:conn.close()
        tokens=[]
        m.screen_access(server).claim(None,'windows','a'*32)
        for redirect in (m.REDIRECT,'https://claude.ai/api/mcp/auth_callback','https://oauth-redirect.googleusercontent.com/r/fixture'):
            status,_,body=req('POST','/register',{'redirect_uris':[redirect],'token_endpoint_auth_method':'none'})
            self.assertEqual(status,201,body);cid=json.loads(body)['client_id']
            verifier='v'*43
            query={'client_id':cid,'redirect_uri':redirect,'response_type':'code','resource':server.resource,'scope':m.SCOPE,'code_challenge_method':'S256','code_challenge':m.challenge(verifier),'state':'fixture'}
            m.screen_access(server).claim(None,'windows','a'*32)
            status,_,page=req('GET','/authorize?'+urlencode(query))
            self.assertEqual(status,200)
            first=not tokens
            self.assertEqual('name="screen_access"' in page,first)
            # Default is a visible form choice, never a grant from page rendering.
            self.assertIn('Command mode: Full Access (automatic execution)',page)
            self.assertNotIn('name="full_access"',page)
            self.assertEqual(m.full_access_active(server),not first)
            nonce=next(reversed(server.pending))
            status,headers,body=req('POST','/approve',{'nonce':nonce,'pair':'shared-fixture-code','screen_access':'1'},form=True)
            if m.redirect_provider(redirect)=='gemini':
                import html,re
                self.assertEqual(status,200)
                self.assertEqual(headers['Referrer-Policy'],'no-referrer')
                target=html.unescape(re.search(r'id="oauth-continue" href="([^"]+)"',body).group(1))
            else:
                self.assertEqual(status,303)
                target=headers['Location']
            self.assertEqual(target.split('?')[0],redirect)
            code=parse_qs(urlsplit(target).query)['code'][0]
            self.assertEqual(req('POST','/approve',{'nonce':nonce,'pair':'shared-fixture-code'},form=True)[0],403)
            token_payload={'grant_type':'authorization_code','client_id':cid,'redirect_uri':redirect,'resource':server.resource,'code':code,'code_verifier':verifier}
            status,_,body=req('POST','/token',token_payload,form=True)
            self.assertEqual(status,200,body);tokens.append(json.loads(body)['access_token'])
            self.assertTrue(m.full_access_active(server))
            self.assertEqual(req('POST','/token',token_payload,form=True)[0],400)
        self.assertEqual(m.connected_providers(server),['chatgpt','claude','gemini'])
        workspace_ids=[]
        for token in tokens:
            status,_,body=req('POST','/mcp',{'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'list_workspaces','arguments':{}}},token)
            self.assertEqual(status,200)
            rows=json.loads(json.loads(body)['result']['content'][0]['text'])['workspaces']
            self.assertEqual(len(rows),1);workspace_ids.append(rows[0]['id'])
        self.assertEqual(len(set(workspace_ids)),3)
        screen=m.screen_access(server)
        self.assertEqual(screen.state(local=True)['grant']['workspace_id'],workspace_ids[0])
        self.assertEqual(screen.state(local=True)['grant']['remaining_captures'],60)
        self.assertTrue(all(m.principal_is_active(server,cid) for cid in server.paired_providers.values()))

        # Reauthorizing a known client follows the disclosed policy, not a
        # remotely supplied Full Access flag. An owner can still choose review.
        def reauthorize(mode=None, change_mode=False):
            status,_,page=req('GET','/authorize?'+urlencode(query))
            self.assertEqual(status,200)
            nonce=next(reversed(server.pending))
            payload={'nonce':nonce,'pair':'shared-fixture-code','full_access':'1'}
            if mode:payload['command_mode']=mode
            status,headers,body=req('POST','/approve',payload,form=True)
            self.assertEqual(status,200)
            import html,re
            target=html.unescape(re.search(r'id="oauth-continue" href="([^"]+)"',body).group(1))
            code=parse_qs(urlsplit(target).query)['code'][0]
            if change_mode:
                # Simulate local owner selecting Need Review before exchange.
                server.full_until=0
                server.grant_epoch=getattr(server,'grant_epoch',0)+1
            status,_,body=req('POST','/token',{**token_payload,'code':code},form=True)
            self.assertEqual(status,200,body)
            return page

        self.assertIn('Command mode: Full Access',reauthorize(change_mode=True))
        self.assertFalse(m.full_access_active(server))
        self.assertIn('Command mode: Need Review',reauthorize())
        self.assertFalse(m.full_access_active(server))
        m.select_full_access(server,None)
        self.assertIn('Command mode: Full Access',reauthorize(mode='review'))
        self.assertFalse(m.full_access_active(server))
