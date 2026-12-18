"""Remembered OAuth session lifecycle, synthetic credentials only."""
import os
import time
import threading
import unittest
from collections import deque
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from prototype import free_device_to_mcp as m
from prototype.oauth_sessions import OAuthSessions

@unittest.skipUnless(os.name=='posix','owner-only POSIX store')
class OAuthSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.origin='https://fixture.invalid'
        self.cid='a'*43
        self.other='b'*43
        self.third='c'*43

    def state(self):
        s=SimpleNamespace(base=self.origin,resource=self.origin+'/mcp',deadline=time.monotonic()+120,
            clients={self.cid:{'redirect_uris':[m.REDIRECT],'grants':['authorization_code','refresh_token']},
                     self.other:{'redirect_uris':['https://claude.ai/api/mcp/auth_callback'],'grants':['authorization_code','refresh_token']},
                     self.third:{'redirect_uris':['https://oauth-redirect.googleusercontent.com/r/fixture'],'grants':['authorization_code','refresh_token']}},
            tokens={},refresh={},pending={},codes={},paired_providers={},workspace_owners={},jobs={},
            jobs_lock=threading.Lock(),auth_lock=threading.RLock(),audit_lock=threading.Lock(),audit=deque(),audit_seq=0,completed=0,full_until=0,
            oauth_sessions=OAuthSessions(self.origin,self.root))
        m.restore_oauth_sessions(s)
        return s

    def issue(self,s,cid,**kwargs):
        response=[]
        h=SimpleNamespace(server=s,send=lambda status,body:response.append((status,body)),error=lambda *args:self.fail(str(args)))
        m.Handler.issue_token(h,cid,True,**kwargs)
        self.assertEqual(response[0][0],200)
        return response[0][1]

    def test_restore_two_providers_without_full_access(self):
        s=self.state()
        first=self.issue(s,self.cid,remember=True)
        second=self.issue(s,self.other,remember=True)
        s.full_until=time.monotonic()+100
        stored=s.oauth_sessions.path.read_text()
        for token in (first['access_token'],first['refresh_token'],second['access_token'],second['refresh_token']):
            self.assertNotIn(token,stored)
        self.assertEqual(s.oauth_sessions.path.stat().st_mode&0o777,0o600)
        fresh=self.state()
        self.assertEqual(m.connected_providers(fresh),['chatgpt','claude'])
        self.assertEqual(m.remembered_providers(fresh),['chatgpt','claude'])
        self.assertTrue(m.principal_is_active(fresh,self.cid))
        self.assertEqual(len(m.list_workspaces(fresh,self.cid)['workspaces']),1)
        self.assertFalse(m.full_access_active(fresh))

    def test_rotation_and_disconnect_survive_restart(self):
        s=self.state()
        old=self.issue(s,self.cid,remember=True)
        old_key=m.digest(old['refresh_token']);old_access=m.digest(old['access_token'])
        r=s.oauth_sessions.records[self.cid]
        fresh=self.state()
        new=self.issue(fresh,self.cid,remember=True,old_refresh=old_key,old_access=old_access,absolute_exp=r['expires'])
        again=self.state()
        self.assertNotIn(old_key,again.refresh)
        self.assertNotIn(old_access,again.tokens)
        self.assertIn(m.digest(new['refresh_token']),again.refresh)
        self.assertEqual(again.oauth_sessions.records[self.cid]['expires'],r['expires'])
        m.forget_provider(again,'chatgpt')
        self.assertFalse(m.principal_is_active(again,self.cid))
        self.assertEqual(self.state().tokens,{})
        self.assertEqual(self.state().refresh,{})

    def test_temporary_connection_not_restored(self):
        s=self.state()
        self.issue(s,self.cid,remember=False)
        self.assertEqual(self.state().tokens,{})

    def test_origin_and_permissions(self):
        s=self.state();self.issue(s,self.cid,remember=True)
        self.assertEqual(OAuthSessions('https://other.invalid',self.root).records,{})
        s.oauth_sessions.path.chmod(0o644)
        with self.assertRaises(ValueError):self.state()

    def test_remember_checkbox_is_explicit(self):
        self.assertIn('name="remember"',m.pairing_page('fixture','chatgpt',True))
        self.assertNotIn('name="remember"',m.pairing_page('fixture','chatgpt',False))


    def test_real_http_refresh_after_restart_and_revoke(self):
        import http.client
        import json
        from http.server import HTTPServer
        from urllib.parse import urlencode
        s=self.state()
        old=self.issue(s,self.cid,remember=True)
        claude=self.issue(s,self.other,remember=True)
        gemini=self.issue(s,self.third,remember=True)
        # Simulate a disconnected client whose access token expired while the
        # bridge was offline. Preserve its original refresh deadline.
        record=dict(s.oauth_sessions.records[self.cid])
        record['access_exp']=int(time.time())-1
        s.oauth_sessions.replace(self.cid,record)
        def open_server():
            state=self.state()
            server=HTTPServer(('127.0.0.1',0),m.Handler)
            server.__dict__.update(state.__dict__)
            thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True)
            thread.start()
            return server,thread
        def request(server,path,data,token=None,form=False):
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            headers={'Content-Type':'application/x-www-form-urlencoded' if form else 'application/json'}
            if token:headers['Authorization']='Bearer '+token
            try:
                conn.request('POST',path,urlencode(data) if form else json.dumps(data),headers)
                res=conn.getresponse();return res.status,json.loads(res.read())
            finally:conn.close()
        def call(server,token):
            return request(server,'/mcp',{'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'list_workspaces','arguments':{}}},token)
        server,thread=open_server()
        try:
            server.clients[self.cid].update(method='none',secret=None)
            self.assertEqual(m.provider_connection_states(server),{
                'chatgpt':'awaiting_refresh','claude':'authorized','gemini':'authorized'})
            self.assertEqual(call(server,old['access_token'])[0],401)
            self.assertEqual(call(server,claude['access_token'])[0],200)
            self.assertEqual(call(server,gemini['access_token'])[0],200)
            payload={'grant_type':'refresh_token','client_id':self.cid,'refresh_token':old['refresh_token']}
            status,new=request(server,'/token',payload,form=True)
            self.assertEqual(status,200,new)
            self.assertEqual(request(server,'/token',payload,form=True)[0],400)
            self.assertEqual(call(server,old['access_token'])[0],401)
            self.assertEqual(m.provider_connection_states(server)['chatgpt'],'authorized')
            self.assertEqual(server.oauth_sessions.records[self.cid]['expires'],record['expires'])
            self.assertEqual(call(server,claude['access_token'])[0],200)
            self.assertEqual(call(server,gemini['access_token'])[0],200)
        finally:server.shutdown();thread.join(2);server.server_close()
        server,thread=open_server()
        try:
            self.assertEqual(call(server,new['access_token'])[0],200)
            m.forget_provider(server,'chatgpt')
            self.assertEqual(call(server,new['access_token'])[0],401)
            self.assertEqual(m.provider_connection_states(server)['chatgpt'],'unlinked')
            self.assertEqual(call(server,claude['access_token'])[0],200)
            self.assertEqual(call(server,gemini['access_token'])[0],200)
        finally:server.shutdown();thread.join(2);server.server_close()
        fresh=self.state()
        self.assertEqual(m.connected_providers(fresh),['claude','gemini'])
        self.assertNotIn(self.cid,fresh.paired_providers.values())

    def test_pairing_consent_grants_access_without_extra_dialog(self):
        s=self.state()
        self.assertFalse(m.full_access_active(s))
        self.issue(s,self.cid,remember=True,pairing_full_access=True)
        self.assertTrue(m.full_access_active(s))
        self.assertIsNone(s.access_duration)
        self.assertTrue(m.full_access_active(self.state()))
        page=m.pairing_page('fixture','chatgpt',True,True)
        self.assertIn('Command mode: Full Access (automatic execution)',page)
        self.assertIn('without per-command review',page)
        self.assertIn('Authorize in Need Review instead',page)
        self.assertNotIn('name="full_access"',page)

    def test_default_selection_does_not_grant_access_or_override_review(self):
        s=self.state()
        self.assertTrue(m.pairing_full_access_default(s))
        self.assertFalse(m.full_access_active(s))
        self.issue(s,self.cid,remember=True,pairing_full_access=False)
        self.assertFalse(m.pairing_full_access_default(s))
        self.assertFalse(m.pairing_full_access_default(self.state()))
        page=m.pairing_page('fixture','claude',True,True,full_access_default=False)
        self.assertIn('Command mode: Need Review',page)
        self.assertNotIn('Authorize in Need Review instead',page)
        m.select_full_access(s,None)
        self.assertTrue(m.pairing_full_access_default(s))
        self.assertTrue(m.pairing_full_access_default(self.state()))
        m.clear_startup_access(s);s.full_until=0
        self.assertFalse(m.pairing_full_access_default(self.state()))

    def test_failed_persistence_does_not_claim_provider_or_workspace(self):
        from unittest.mock import patch
        s=self.state()
        errors=[]
        h=SimpleNamespace(server=s,send=lambda *args:self.fail('issued despite storage failure'),error=lambda *args:errors.append(args))
        with patch.object(s.oauth_sessions,'replace',side_effect=OSError('fixture')):
            m.Handler.issue_token(h,self.cid,True,remember=True)
        self.assertEqual(errors,[('server_error',500)])
        self.assertEqual(s.paired_providers,{})
        self.assertEqual(s.workspace_owners,{})
        self.assertEqual(s.tokens,{})
        self.issue(s,self.cid,remember=True)
        self.assertTrue(m.principal_is_active(s,self.cid))

    def test_expired_access_restores_refresh_only_and_expired_grant_restores_nothing(self):
        s=self.state()
        self.issue(s,self.cid,remember=True)
        record=dict(s.oauth_sessions.records[self.cid])
        record['access_exp']=int(time.time())-1
        s.oauth_sessions.replace(self.cid,record)
        fresh=self.state()
        self.assertEqual(fresh.tokens,{})
        self.assertIn(record['refresh'],fresh.refresh)
        self.assertEqual(m.connected_providers(fresh),[])
        self.assertEqual(m.remembered_providers(fresh),['chatgpt'])
        record['expires']=record['access_exp']
        s.oauth_sessions.replace(self.cid,record)
        fresh=self.state()
        self.assertEqual(fresh.tokens,{})
        self.assertEqual(fresh.refresh,{})
        self.assertEqual(fresh.paired_providers,{})

    def test_corruption_fails_closed_without_overwriting_file(self):
        s=self.state()
        self.issue(s,self.cid,remember=True)
        s.oauth_sessions.path.write_text('{invalid-json')
        with self.assertRaises(ValueError):self.state()
        self.assertEqual(s.oauth_sessions.path.read_text(),'{invalid-json')

    def test_failed_atomic_replace_preserves_previous_refresh(self):
        from unittest.mock import patch
        s=self.state()
        old=self.issue(s,self.cid,remember=True)
        before=s.oauth_sessions.path.read_bytes()
        errors=[]
        h=SimpleNamespace(server=s,send=lambda *args:self.fail('issued despite storage failure'),error=lambda *args:errors.append(args))
        with patch('prototype.oauth_sessions.os.replace',side_effect=OSError('fixture')):
            m.Handler.issue_token(h,self.cid,True,remember=True,old_refresh=m.digest(old['refresh_token']),old_access=m.digest(old['access_token']),absolute_exp=s.oauth_sessions.records[self.cid]['expires'])
        self.assertEqual(errors,[('server_error',500)])
        self.assertEqual(s.oauth_sessions.path.read_bytes(),before)
        self.assertIn(m.digest(old['refresh_token']),self.state().refresh)

    def test_unapproved_registration_expiration_preserves_approved_and_pending(self):
        s=self.state()
        self.issue(s,self.cid,remember=True)
        stale='c'*43
        s.clients[stale]=dict(s.clients[self.other])
        now=time.monotonic()
        s.unapproved_clients={self.cid:now-1,self.other:now-1,stale:now-1}
        s.pending={'fixture':({'client_id':self.other},now+20)}
        m.prune_unapproved_registrations(s)
        self.assertNotIn(stale,s.clients)
        self.assertIn(self.cid,s.clients)
        self.assertIn(self.other,s.clients)

    def test_explicit_startup_preference_restores_only_same_clients(self):
        s=self.state()
        self.issue(s,self.cid,remember=True)
        s.oauth_sessions.set_startup_access({self.cid},None)
        fresh=self.state()
        self.assertTrue(m.full_access_active(fresh))
        self.assertTrue(m.startup_access_enabled(fresh))
        self.assertIsNone(fresh.access_duration)
        self.issue(fresh,self.other,remember=True)
        self.assertFalse(m.full_access_active(fresh))
        self.assertFalse(m.startup_access_enabled(self.state()))

    def test_manual_revocation_and_fresh_pairing_clear_startup_preference(self):
        s=self.state()
        self.issue(s,self.cid,remember=True)
        s.oauth_sessions.set_startup_access({self.cid},60)
        fresh=self.state()
        m.clear_startup_access(fresh)
        self.assertFalse(m.full_access_active(self.state()))
        fresh.oauth_sessions.set_startup_access({self.cid},60)
        self.issue(fresh,self.cid,remember=True)
        self.assertFalse(m.full_access_active(self.state()))
        self.assertFalse(m.startup_access_enabled(self.state()))

    def test_startup_preference_survives_refresh_not_disconnect(self):
        s=self.state()
        old=self.issue(s,self.cid,remember=True)
        s.oauth_sessions.set_startup_access({self.cid},15)
        fresh=self.state()
        self.issue(fresh,self.cid,remember=True,old_refresh=m.digest(old['refresh_token']),old_access=m.digest(old['access_token']),absolute_exp=fresh.oauth_sessions.records[self.cid]['expires'])
        again=self.state()
        self.assertTrue(m.full_access_active(again))
        self.assertEqual(again.access_duration,15)
        m.forget_provider(again,'chatgpt')
        self.assertFalse(m.startup_access_enabled(self.state()))

    def test_no_preference_for_unremembered_or_invalid_clients(self):
        s=self.state()
        self.issue(s,self.cid,remember=True)
        with self.assertRaises(ValueError):s.oauth_sessions.set_startup_access({self.cid,self.other},None)
        with self.assertRaises(ValueError):s.oauth_sessions.set_startup_access({self.cid},0)
        self.assertFalse(m.full_access_active(self.state()))

    def test_local_full_choice_remembers_all_linked_even_awaiting_refresh(self):
        s=self.state()
        self.issue(s,self.cid,remember=True)
        self.issue(s,self.other,remember=True)
        for token in s.tokens.values():
            if token['client_id']==self.other:token['exp']=0
        s.deadline=float('inf')
        m.select_full_access(s,None)
        self.assertEqual(set(s.oauth_sessions.startup_access['clients']),{self.cid,self.other})
        self.assertIsNone(s.oauth_sessions.startup_access['expires_at'])
        fresh=self.state()
        self.assertTrue(m.full_access_active(fresh))
        m.clear_startup_access(fresh);fresh.full_until=0
        self.assertFalse(m.full_access_active(self.state()))

    def test_timed_choice_does_not_restart_original_timer(self):
        from unittest.mock import patch
        s=self.state();self.issue(s,self.cid,remember=True)
        s.deadline=float('inf')
        m.select_full_access(s,15)
        policy=dict(s.oauth_sessions.startup_access)
        self.assertEqual(policy['minutes'],15)
        self.assertGreater(policy['expires_at'],time.time())
        fresh=self.state()
        self.assertEqual(fresh.oauth_sessions.startup_access,policy)
        # Bridge downtime counts towards original wall-clock deadline.
        with patch('prototype.oauth_sessions.time.time',return_value=policy['expires_at']-20):
            fresh=self.state()
            self.assertTrue(m.full_access_active(fresh))
            self.assertLessEqual(fresh.full_until-time.monotonic(),20.1)
        with patch('prototype.oauth_sessions.time.time',return_value=policy['expires_at']+1):
            fresh=self.state()
            self.assertIsNone(fresh.oauth_sessions.startup_access)
            self.assertFalse(m.full_access_active(fresh))

    def test_temporary_provider_does_not_inherit_saved_choice(self):
        s=self.state();self.issue(s,self.cid,remember=True)
        self.issue(s,self.other,remember=False)
        m.select_full_access(s,None)
        self.assertTrue(m.full_access_active(s))
        self.assertIsNone(s.oauth_sessions.startup_access)
        self.assertFalse(m.full_access_active(self.state()))

    def test_legacy_timed_preference_is_not_silently_renewed(self):
        import json
        s=self.state();self.issue(s,self.cid,remember=True)
        data=json.loads(s.oauth_sessions.path.read_text())
        data['startup_access']={'clients':[self.cid],'minutes':60}
        s.oauth_sessions.path.write_text(json.dumps(data))
        self.assertFalse(m.full_access_active(self.state()))

    def test_local_dashboard_full_mode_is_saved_and_review_clears(self):
        import http.client,json
        from http.server import HTTPServer
        s=self.state();self.issue(s,self.cid,remember=True);self.issue(s,self.other,remember=True)
        s.ui_nonce='fixture';s.deadline=float('inf')
        server=HTTPServer(('127.0.0.1',0),m.Dashboard);server.mcp=s
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
        def post(body,nonce='fixture'):
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            try:
                conn.request('POST','/access-mode',json.dumps(body),{'Content-Type':'application/json','Origin':'http://127.0.0.1:'+str(server.server_port),'X-Local-Nonce':nonce})
                result=conn.getresponse();result.read();return result.status
            finally:conn.close()
        try:
            self.assertEqual(post({'mode':'full','confirm':'I understand','no_expiration':True},'wrong'),403)
            self.assertIsNone(s.oauth_sessions.startup_access)
            self.assertEqual(post({'mode':'full','confirm':'I understand','no_expiration':True}),204)
            self.assertTrue(m.full_access_active(self.state()))
            self.assertEqual(post({'mode':'review'}),204)
            self.assertFalse(m.full_access_active(self.state()))
        finally:server.shutdown();thread.join(2);server.server_close()
