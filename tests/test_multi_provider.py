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

    def test_mixed_provider_callbacks_rejected(self):
        self.assertEqual(m.registration_error({'redirect_uris':[m.REDIRECT,'https://claude.ai/api/mcp/auth_callback']}),'redirect_uris')

    def test_provider_activity_tabs(self):
        for provider in ('chatgpt','claude','gemini'):
            self.assertIn('data-provider="'+provider+'"',m.DASHBOARD_HTML)
        self.assertIn('activityProvider',m.DASHBOARD_JS)
