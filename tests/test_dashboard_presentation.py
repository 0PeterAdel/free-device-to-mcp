"""Dashboard presentation and loopback state contracts; no remote commands."""
import importlib.util
import http.client
import json
from pathlib import Path
from collections import deque
from http.server import HTTPServer
import threading
import time
import unittest
from html.parser import HTMLParser

SOURCE = Path(__file__).resolve().parents[1] / 'prototype' / 'free_device_to_mcp.py'
spec = importlib.util.spec_from_file_location('dashboard_runtime', SOURCE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = {}
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            if attrs['id'] in self.ids:
                raise AssertionError('duplicate id: '+attrs['id'])
            self.ids[attrs['id']] = attrs

class DashboardTests(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace
        self.state = SimpleNamespace(deadline=time.monotonic()+60, audit_lock=threading.Lock(),
            audit=deque(), completed=0, tokens={}, jobs_lock=threading.Lock(),
            jobs={}, ui_nonce='test-only', resource='https://example.invalid/mcp',
            pair_used=False, local_pair='test-pair', full_until=0)
        self.http=HTTPServer(('127.0.0.1',0),m.Dashboard)
        self.http.mcp=self.state
        self.thread=threading.Thread(target=self.http.serve_forever,kwargs={'poll_interval':0.05},daemon=True)
        self.thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.thread.join,2)
        self.addCleanup(self.http.shutdown)

    def get(self,path):
        conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
        try:
            conn.request('GET',path)
            r=conn.getresponse()
            self.assertEqual(r.status,200)
            return r.read().decode()
        finally:
            conn.close()

    def test_setup_collapsed_and_access_controls_present(self):
        markup=Markup()
        markup.feed(self.get('/'))
        self.assertIn('hidden',markup.ids['connection-setup'])
        self.assertEqual(markup.ids['connect-more']['aria-expanded'],'false')
        self.assertEqual(markup.ids['chat-status']['data-state'],'off')
        self.assertEqual(markup.ids['events']['role'],'log')
        for id in ('review-mode','full-mode','jobs','client','theme','export','filter','pair','url'):
            self.assertIn(id,markup.ids)

    def test_shared_url_and_actual_provider_status(self):
        self.state.clients={}
        for provider,uri in [('chatgpt',m.REDIRECT),('claude','https://claude.ai/api/mcp/auth_callback'),('gemini','https://oauth-redirect.googleusercontent.com/r/demo')]:
            self.state.clients={'test':{'redirect_uris':[uri]}}
            self.state.tokens={'test':{'exp':time.monotonic()+50,'client_id':'test'}}
            state=json.loads(self.get('/state'))
            self.assertEqual(state['connected_provider'],provider)
            self.assertEqual(state['url'],self.state.resource)
        self.state.tokens.clear()
        self.assertIsNone(json.loads(self.get('/state'))['connected_provider'])

    def test_access_preference_is_dynamic_and_requires_local_consent(self):
        markup=Markup();markup.feed(self.get('/'))
        self.assertNotIn('first-access',markup.ids)
        self.assertIn('startup-full-access',markup.ids)
        self.assertIn('disabled',markup.ids['startup-full-access'])
        js=self.get('/app.js')
        self.assertIn("event.isTrusted",js)
        self.assertIn("fetch('/startup-access'",js)
        self.assertIn("storeFullPreference(minutes)",js)
        self.assertNotIn("changeAccess('full',60)",js)
        self.assertIn("await confirmAction('Enable Full Access",js)
        self.assertIn("if(e.isTrusted)finish(true)",js)
        self.assertIn("return ok&&before===approvalState()",js)
        self.assertNotRegex(js,r"\b(?:confirm|alert|prompt)\s*\(")
        state=json.loads(self.get('/state'))
        self.assertEqual(state['access_mode'],'review')
        self.state.access_duration=120
        self.state.session_duration=480
        state=json.loads(self.get('/state'))
        self.assertEqual(state['access_duration'],120)
        self.assertEqual(state['session_duration'],480)

    def test_terminal_and_provider_assets(self):
        css=self.get('/style.css')
        js=self.get('/app.js')
        html=self.get('/')
        self.assertNotIn('Local terminal',html)
        for provider in ('chatgpt','claude','gemini'):
            self.assertIn('provider-brand-'+provider+'" aria-hidden="true"><svg',html)
        self.assertIn("node('header','terminal-bar terminal-entry-head')",js)
        self.assertIn("row.append(head,body)",js)
        self.assertIn('.terminal-entry-body',css)
        self.assertIn('.terminal-entry',css)
        self.assertIn("provider-status[data-state='on']",css)
        self.assertIn("providerState",js)
        self.assertIn("JSON.stringify(e.command)",js)
        self.assertIn('textContent',js)
        self.assertNotIn('.innerHTML',js)

    def test_accessibility_overrides_follow_all_materials(self):
        css=self.get('/style.css')
        override=css.rsplit('# Apply accessibility',1)[-1] if '# Apply accessibility' in css else css
        self.assertIn(':root body :is(button,input,select,textarea,a[href],[tabindex]):focus-visible',override)
        self.assertIn('outline:2px solid Highlight!important',override)
        self.assertIn('@media(prefers-reduced-motion:reduce)',override)
        self.assertIn('color:GrayText!important',override)
        self.assertGreater(css.rfind('outline:2px solid Highlight!important'),css.rfind(":root[data-theme='terminal'] .panel"))

    def test_theme_preview_is_static_and_sandboxed(self):
        for theme in ('system','light','dark'):
            path='/theme-preview?theme='+theme
            doc=self.get(path)
            self.assertIn('data-theme="'+theme+'" data-theme-preview="true"',doc)
            self.assertNotIn('<script',doc)
            self.assertNotIn(self.state.local_pair,doc)
            self.assertNotIn(self.state.ui_nonce,doc)
            self.assertNotIn(self.state.resource,doc)
            self.assertIn('href="/style.css"',doc)
            markup=Markup();markup.feed(doc)
            for id in ('events','auth','access-status','chat-status'):
                self.assertIn(id,markup.ids)
            conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
            try:
                conn.request('GET',path)
                res=conn.getresponse()
                policy=res.getheader('Content-Security-Policy')
                self.assertIn("sandbox allow-same-origin",policy)
                self.assertIn("frame-ancestors 'self'",policy)
                self.assertNotIn('allow-scripts',policy)
                self.assertNotIn('connect-src',policy)
                res.read()
                conn.request('GET','/theme-preview?theme=unknown')
                res=conn.getresponse()
                self.assertEqual(res.status,404)
                res.read()
            finally:conn.close()

    def test_authorization_not_heartbeat(self):
        self.assertFalse(json.loads(self.get('/state'))['connected'])
        self.state.tokens['test']={'exp':time.monotonic()+50}
        self.assertTrue(json.loads(self.get('/state'))['connected'])
        self.state.deadline=time.monotonic()-1
        self.assertFalse(json.loads(self.get('/state'))['connected'])

    def test_home_permissions_hidden_but_settings_remain(self):
        html=self.get('/')
        self.assertIn('class="panel permission-overview" aria-label="Device permissions" hidden',html)
        markup=Markup();markup.feed(html)
        for id in ('settings-files','settings-screen','home-file-status','home-screen-status'):
            self.assertIn(id,markup.ids)
        self.assertIn('.layout>.permission-overview[hidden]{display:none!important}',self.get('/style.css'))

    def test_full_file_settings_no_folder_field(self):
        markup=Markup();markup.feed(self.get('/'))
        self.assertNotIn('scope-root',markup.ids)
        self.assertIn('scope-workspace',markup.ids)
        self.assertIn('Allow full file access',self.get('/'))
        self.assertIn("confirm:'Grant full file access'",self.get('/app.js'))
