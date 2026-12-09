import contextlib
import http.client
from http.server import HTTPServer
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from collections import deque
import unittest
from unittest import mock

import start
from prototype import free_device_to_mcp as m


class FakeTunnelConnection:
    def __init__(self, connect_error=None, request_error=None, response_error=None, read_error=None, payload=b'{"tunnels": []}', status=200):
        self.connect_error=connect_error
        self.request_error=request_error
        self.response_error=response_error
        self.read_error=read_error
        self.payload=payload
        self.status=status
        self.closed=False

    def connect(self):
        if self.connect_error is not None:
            raise self.connect_error

    def request(self, method, path):
        if self.request_error is not None:
            raise self.request_error

    def getresponse(self):
        if self.response_error is not None:
            raise self.response_error
        def read(size):
            if self.read_error is not None:
                raise self.read_error
            return self.payload
        return SimpleNamespace(status=self.status, read=read)

    def close(self):
        self.closed=True


@contextlib.contextmanager
def non_root_launcher():
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(start.os, 'geteuid', return_value=1000, create=True))
        if os.name == 'nt':
            import ctypes
            stack.enter_context(mock.patch.object(ctypes.windll.shell32, 'IsUserAnAdmin', return_value=False))
        yield


class LauncherTests(unittest.TestCase):
    def test_duration_arguments(self):
        self.assertEqual(start.duration_arguments(None), ['--no-expiration'])
        self.assertEqual(start.duration_arguments(60), ['--minutes','60'])
        for v in (True,0,1441,'60'):
            with self.assertRaises(ValueError): start.duration_arguments(v)

    def test_only_matching_https_tunnel(self):
        origin="https://fixture.ngrok-free.dev"
        good={"public_url":origin,"config":{"addr":"http://127.0.0.1:8769"}}
        self.assertEqual(start.matching_origins([good]),{origin})
        for addr in ("http://127.0.0.1:8770","http://0.0.0.0:8769","http://example.com:8769"):
            self.assertEqual(start.matching_origins([{**good,"config":{"addr":addr}}]),set())
        self.assertEqual(start.matching_origins([{"public_url":"https://unrelated.com","config":good["config"]}]),set())

    def test_refused_initial_connection_is_absent(self):
        connection=FakeTunnelConnection(connect_error=ConnectionRefusedError())
        self.assertIsNone(start.read_tunnels(platform='posix',connection_factory=lambda *args,**kwargs:connection))
        self.assertTrue(connection.closed)

    def test_windows_initial_connect_timeout_is_absent_after_bounded_retry(self):
        connections=[]
        def factory(*args,**kwargs):
            connection=FakeTunnelConnection(connect_error=TimeoutError('timed out'))
            connections.append(connection)
            return connection
        self.assertIsNone(start.read_tunnels(platform='nt',connection_factory=factory))
        self.assertEqual(len(connections),start.NGROK_CONNECT_ATTEMPTS)
        self.assertTrue(all(connection.closed for connection in connections))
        # A connect timeout on POSIX is ambiguous, not proof that no agent exists.
        with self.assertRaises(RuntimeError):
            start.read_tunnels(platform='posix',connection_factory=factory)

    def test_established_connection_timeout_aborts_without_second_agent(self):
        cases=(('response_error',TimeoutError('timed out')),
               ('response_error',ConnectionResetError('reset')),
               ('read_error',TimeoutError('read timed out')))
        for stage,error in cases:
            with self.subTest(stage=stage,error=type(error).__name__):
                def factory(*args,**kwargs):
                    return FakeTunnelConnection(**{stage:error})
                with mock.patch.object(start.http.client,'HTTPConnection',factory), \
                     mock.patch.object(start,'load_config',return_value={}), \
                     mock.patch.object(start,'ngrok_binary') as binary, \
                     mock.patch.object(start.subprocess,'Popen') as popen, \
                     mock.patch.object(sys,'argv',['start.py','--url','https://fixture.ngrok-free.dev','--browser']), \
                     non_root_launcher():
                    stderr=io.StringIO()
                    with contextlib.redirect_stderr(stderr):
                        self.assertEqual(start.main(),1)
                self.assertIn('accepted a connection but did not return tunnel data',stderr.getvalue())
                binary.assert_not_called()
                popen.assert_not_called()

    def test_successful_matching_tunnel_reuse_starts_no_ngrok(self):
        origin='https://fixture.ngrok-free.dev'
        payload=json.dumps({'tunnels':[{'public_url':origin,'config':{'addr':'http://127.0.0.1:8769'}}]}).encode()
        def factory(*args,**kwargs):
            return FakeTunnelConnection(payload=payload)
        class Bridge:
            returncode=0
            def poll(self):
                return 0
        bridge=Bridge()
        with mock.patch.object(start.http.client,'HTTPConnection',factory), \
             mock.patch.object(start,'load_config',return_value={}), \
             mock.patch.object(start,'save_config') as save, \
             mock.patch.object(start,'ngrok_binary') as binary, \
             mock.patch.object(start.subprocess,'Popen',return_value=bridge) as popen, \
             mock.patch.object(sys,'argv',['start.py','--url',origin,'--no-app']), \
             non_root_launcher():
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(start.main(),0)
        binary.assert_not_called()
        save.assert_called_once_with(origin,60)
        popen.assert_called_once()
        argv=popen.call_args.args[0]
        self.assertEqual(Path(argv[1]),start.ROOT/'prototype'/'free_device_to_mcp.py')

    def test_config_path_keeps_linux_state_and_uses_appdata_on_windows(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)
            legacy=home/'.config'/'free-device-to-mcp'/'launcher.json'
            self.assertEqual(start.config_path(platform='posix',environ={},home=home),legacy)
            native=home/'Roaming'/'free-device-to-mcp'/'launcher.json'
            self.assertEqual(start.config_path(platform='nt',environ={'APPDATA':str(home/'Roaming')},home=home),native)
            legacy.parent.mkdir(parents=True);legacy.write_text('{}',encoding='utf-8')
            self.assertEqual(start.config_path(platform='nt',environ={'APPDATA':str(home/'Roaming')},home=home),legacy)
            native.parent.mkdir(parents=True);native.write_text('{}',encoding='utf-8')
            self.assertEqual(start.config_path(platform='nt',environ={'APPDATA':str(home/'Roaming')},home=home),native)

    def test_ngrok_discovery_checks_windows_locations(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)
            target=home/'ngrok'/'ngrok.exe'
            target.parent.mkdir();target.write_text('',encoding='utf-8')
            self.assertEqual(start.ngrok_binary(platform='nt',environ={},home=home,which=lambda name:None),str(target))
            choco=home/'chocolatey'/'bin'/'ngrok.exe'
            choco.parent.mkdir(parents=True);choco.write_text('',encoding='utf-8')
            self.assertEqual(start.ngrok_binary(platform='nt',environ={'ChocolateyInstall':str(home/'chocolatey')},home=home/'other',which=lambda name:None),str(choco))
            posix=home/'.local'/'bin'/'ngrok'
            posix.parent.mkdir(parents=True);posix.write_text('',encoding='utf-8')
            self.assertEqual(start.ngrok_binary(platform='posix',environ={},home=home,which=lambda name:None),str(posix))
            self.assertEqual(start.ngrok_binary(platform='nt',environ={},home=home,which=lambda name:'C:/bin/ngrok.exe'),'C:/bin/ngrok.exe')

    def test_parse_ngrok_version(self):
        self.assertEqual(start.parse_ngrok_version('ngrok version 3.3.1\n'), (3, 3, 1))
        self.assertEqual(start.parse_ngrok_version('ngrok version 3.39.13\r\n'), (3, 39, 13))
        self.assertEqual(start.parse_ngrok_version('ngrok version 4.0'), (4, 0, 0))
        self.assertIsNone(start.parse_ngrok_version(''))
        self.assertIsNone(start.parse_ngrok_version(None))

    def test_outdated_ngrok_emits_outdated_stage_before_launch(self):
        with mock.patch.object(start,'read_tunnels',return_value=None), \
             mock.patch.object(start,'load_config',return_value={'origin':'https://fixture.ngrok-free.dev','minutes':60}), \
             mock.patch.object(start,'ngrok_binary',return_value='ngrok'), \
             mock.patch.object(start,'ngrok_version',return_value=(3,3,1)), \
             mock.patch.object(start.subprocess,'Popen') as popen, \
             mock.patch.object(sys,'argv',['start.py','--no-app','--desktop-child']), \
             mock.patch.object(sys,'stdin',io.StringIO('')), \
             mock.patch.object(start,'desktop_stop_event',return_value=threading.Event()), \
             non_root_launcher():
            stderr=io.StringIO()
            with contextlib.redirect_stderr(stderr):
                self.assertEqual(start.main(),1)
        self.assertIn('FREEMCP_STARTUP:ngrok-outdated',stderr.getvalue())
        self.assertIn('3.3.1',stderr.getvalue())
        popen.assert_not_called()

    def test_outdated_free_tier_ngrok_exit_emits_outdated_stage(self):
        exited=SimpleNamespace(poll=lambda:1,terminate=lambda:None,wait=lambda timeout=None:1,kill=lambda:None)
        with mock.patch.object(start,'read_tunnels',return_value=None), \
             mock.patch.object(start,'load_config',return_value={'origin':'https://fixture.ngrok-free.dev','minutes':60}), \
             mock.patch.object(start,'ngrok_binary',return_value='ngrok'), \
             mock.patch.object(start,'ngrok_version',return_value=(3,20,0)), \
             mock.patch.object(start.subprocess,'Popen',return_value=exited), \
             mock.patch.object(sys,'argv',['start.py','--no-app','--desktop-child']), \
             mock.patch.object(sys,'stdin',io.StringIO('')), \
             mock.patch.object(start,'desktop_stop_event',return_value=threading.Event()), \
             non_root_launcher():
            stderr=io.StringIO()
            with contextlib.redirect_stderr(stderr):
                self.assertEqual(start.main(),1)
        self.assertIn('FREEMCP_STARTUP:ngrok-outdated',stderr.getvalue())
        self.assertIn('3.20.0',stderr.getvalue())

    def test_doubled_ngrok_domain_rejected(self):
        with self.assertRaises(ValueError):
            start.ngrok_origin('fixture.ngrok-free.devfixture.ngrok-free.dev')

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
        return self.post_payload({'minutes':minutes},nonce,origin)

    def post_payload(self,payload,nonce='test-nonce',origin=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
        try:
            conn.request('POST','/session-duration',json.dumps(payload),{'Content-Type':'application/json','Origin':origin or 'http://127.0.0.1:'+str(self.http.server_port),'X-Local-Nonce':nonce})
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

    def test_no_expiration_requires_explicit_local_opt_in(self):
        old=self.state.deadline
        exp=self.state.tokens['test']['exp']
        for payload in ({'no_expiration':False},{'no_expiration':1},{'minutes':None},{'minutes':60,'no_expiration':True}):
            self.assertEqual(self.post_payload(payload),409)
        self.assertEqual(self.post_payload({'no_expiration':True},nonce='wrong'),403)
        self.assertEqual(self.post_payload({'no_expiration':True},origin='https://foreign.invalid'),403)
        self.assertEqual(self.state.deadline,old)
        self.assertEqual(self.post_payload({'no_expiration':True}),204)
        self.assertEqual(self.state.deadline,float('inf'))
        self.assertEqual(self.state.full_until,0)
        self.assertEqual(self.state.tokens['test']['exp'],exp)
        self.assertEqual(self.post(30),204)
        self.assertLessEqual(self.state.deadline-time.monotonic(),1800.001) # Floating-point clock rounding

    def test_unlimited_state_is_json_null(self):
        self.state.deadline=float('inf')
        self.state.jobs={}
        self.state.completed=0
        self.state.resource='https://fixture.ngrok-free.dev/mcp'
        self.state.pair_used=True
        conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
        try:
            conn.request('GET','/state')
            r=conn.getresponse()
            self.assertEqual(r.status,200)
            self.assertIsNone(json.loads(r.read())['remaining'])
        finally:
            conn.close()

    def test_unlimited_runtime_keeps_oauth_bounded(self):
        self.state.deadline=float('inf')
        self.state.resource='https://fixture.ngrok-free.dev/mcp'
        self.state.refresh={}
        responses=[]
        handler=SimpleNamespace(server=self.state,send=lambda *a:responses.append(a))
        now=time.monotonic()
        m.Handler.issue_token(handler,'fixture',True)
        self.assertLessEqual(responses[-1][1]['expires_in'],1800)
        exp=next(iter(self.state.refresh.values()))['exp']
        self.assertLessEqual(exp,now+86401)
        m.Handler.issue_token(handler,'fixture',True,exp)
        self.assertEqual(next(reversed(self.state.refresh.values()))['exp'],exp)

    def test_full_access_one_hour_and_local_confirmation(self):
        self.state.deadline=time.monotonic()+7200
        self.state.full_until=0
        def change(payload,nonce='test-nonce'):
            conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
            try:
                conn.request('POST','/access-mode',json.dumps(payload),{'Content-Type':'application/json','Origin':'http://127.0.0.1:'+str(self.http.server_port),'X-Local-Nonce':nonce})
                r=conn.getresponse();r.read();return r.status
            finally:conn.close()
        self.assertEqual(change({'mode':'full','confirm':'I understand'},'bad'),403)
        self.assertEqual(change({'mode':'full'}),409)
        self.assertEqual(change({'mode':'full','confirm':'I understand'}),204)
        self.assertGreater(self.state.full_until-time.monotonic(),3595)
        self.assertLessEqual(self.state.full_until,time.monotonic()+3600)
        self.assertEqual(change({'mode':'review'}),204)
        self.assertEqual(self.state.full_until,0)

    def test_custom_and_unlimited_full_access_are_local_and_oauth_bounded(self):
        self.state.deadline=float('inf')
        self.state.full_until=0
        def change(payload,nonce='test-nonce',origin=None):
            conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
            try:
                conn.request('POST','/access-mode',json.dumps(payload),{'Content-Type':'application/json','Origin':origin or 'http://127.0.0.1:'+str(self.http.server_port),'X-Local-Nonce':nonce})
                r=conn.getresponse();r.read();return r.status
            finally:conn.close()
        base={'mode':'full','confirm':'I understand'}
        for value in (0,1441,True,'60',None,2.5):
            self.assertEqual(change({**base,'minutes':value}),409)
        for extra in ({'no_expiration':False},{'no_expiration':1},{'minutes':60,'no_expiration':True}):
            self.assertEqual(change({**base,**extra}),409)
        self.assertEqual(change({**base,'no_expiration':True},'bad'),403)
        self.assertEqual(change({**base,'no_expiration':True},origin='https://foreign.invalid'),403)
        self.assertEqual(change({'mode':'full','no_expiration':True}),409)
        self.assertEqual(self.state.full_until,0)
        exp=self.state.tokens['test']['exp']
        self.assertEqual(change({**base,'minutes':15}),204)
        self.assertGreater(m.full_access_remaining(self.state),890)
        self.assertLessEqual(m.full_access_remaining(self.state),900)
        self.assertEqual(change({**base,'no_expiration':True}),204)
        self.assertIsNone(m.full_access_remaining(self.state))
        self.assertEqual(self.state.tokens['test']['exp'],exp)
        self.state.jobs={};self.state.completed=0;self.state.resource='https://fixture.ngrok-free.dev/mcp';self.state.pair_used=True
        conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
        try:
            conn.request('GET','/state')
            r=conn.getresponse()
            self.assertEqual(r.status,200)
            self.assertIsNone(json.loads(r.read())['access_remaining'])
        finally:conn.close()
        self.state.tokens['test']['exp']=time.monotonic()-1
        self.assertFalse(m.full_access_active(self.state))
        self.assertEqual(change({**base,'no_expiration':True}),409)
        self.assertEqual(change({'mode':'review'}),204)
        self.assertEqual(self.state.full_until,0)

    def test_no_access_timer_still_bounded_by_bridge(self):
        self.state.deadline=time.monotonic()+30
        self.state.full_until=float('inf')
        self.assertGreater(m.full_access_remaining(self.state),25)
        self.assertLessEqual(m.full_access_remaining(self.state),30)


class OptionalScreenLauncherTests(unittest.TestCase):
    def test_helper_is_explicit_and_fixed(self):
        import sys
        self.assertIsNone(start.screen_helper_arguments(False))
        self.assertEqual(start.screen_helper_arguments(True),[sys.executable,str(start.ROOT/'portable_screen.py')])
