import base64
import json
import unittest
from unittest.mock import patch
from prototype.screen_access import ScreenAccess,MAX_SCREEN_BYTES
import native_screen


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.s=ScreenAccess(lambda:self.now)
        self.client='client-a'
        self.workspace='workspace-a'
        self.image=base64.b64encode(b'\xff\xd8\xffsynthetic-jpeg\xff\xd9').decode()

    def allow(self):
        self.s.claim(self.client)
        self.s.allow(self.client,self.workspace,10,1000)

    def request(self):
        return self.s.request(self.client,self.workspace,'Verify UI')['id']

    def test_permission_claim_and_image_result(self):
        with self.assertRaises(ValueError):self.request()
        with self.assertRaises(ValueError):self.s.allow(self.client,self.workspace,10,1000)
        self.allow()
        sid=self.request()
        self.assertEqual(json.loads(self.s.result(self.client,self.workspace,sid)[0]['text'])['status'],'queued')
        self.assertIsNone(self.s.claim('other'))
        self.assertEqual(self.s.claim(self.client)['id'],sid)
        self.assertIsNone(self.s.claim(self.client))
        self.s.complete(self.client,sid,self.image)
        self.assertEqual(self.s.result(self.client,self.workspace,sid)[1],{'type':'image','mimeType':'image/jpeg','data':self.image})
        with self.assertRaises(ValueError):self.s.result('other',self.workspace,sid)
        with self.assertRaises(ValueError):self.s.result(self.client,'other',sid)
        self.s.revoke()
        with self.assertRaises(ValueError):self.s.result(self.client,self.workspace,sid)

    def test_limits_expiry_and_heartbeat(self):
        self.allow()
        sid=self.request()
        with self.assertRaises(ValueError):self.request()
        self.s.claim(self.client)
        with self.assertRaises(ValueError):self.s.complete(self.client,sid,'not-base64')
        with self.assertRaises(ValueError):self.s.complete(self.client,sid,base64.b64encode(b'x'*(MAX_SCREEN_BYTES+1)).decode())
        self.s.complete(self.client,sid,None)
        with self.assertRaises(ValueError):self.request()
        self.now+=9
        self.assertIsNone(self.s.state(local=True)['grant'])
        self.s.claim(self.client)
        with self.assertRaises(ValueError):self.request()
        self.s.allow(self.client,self.workspace,1,1000)
        for i in range(6):
            if i:
                self.now+=5;self.s.claim(self.client)
                self.now+=5;self.s.claim(self.client)
            sid=self.request();self.s.claim(self.client);self.s.complete(self.client,sid,self.image)
        self.now+=5;self.s.claim(self.client)
        self.assertEqual(self.s.state(local=True)['grant']['remaining_captures'],0)
        self.now+=5;self.s.claim(self.client)
        with self.assertRaises(ValueError):self.request()

    def test_revocation_during_capture(self):
        self.allow();sid=self.request();self.s.claim(self.client);self.s.revoke()
        with self.assertRaises(ValueError):self.s.complete(self.client,sid,self.image)
        self.assertIsNone(self.s.state(local=True)['job'])

    def test_native_helper_notifies_then_captures_once(self):
        calls=[]
        def request(method,path,body=None,nonce=None):
            calls.append(path)
            if path=='/screen-helper':return {'nonce':'fixture'}
            if path=='/screen-claim':
                return {'job':{'id':'fixture-id'}} if 'backend' in body else {'active':True}
            self.assertEqual(body,{'id':'fixture-id','data':self.image})
            return {}
        with patch.object(native_screen,'available',return_value=True),patch.object(native_screen,'local_request',side_effect=request),patch.object(native_screen,'capture_jpeg',side_effect=lambda *_:calls.append('capture') or self.image):
            native_screen.step(lambda:True,lambda:calls.append('notify') or True)
        self.assertEqual(calls,['/screen-helper','/screen-claim','notify','/screen-claim','capture','/screen-claim','/screen-result'])

    def test_display_revocation_during_capture_is_sticky(self):
        for failure in ('revoked','transport'):
            with self.subTest(failure=failure):
                clock=[100]
                checks=[]
                helper='a'*32
                def request(method,path,body=None,nonce=None):
                    if path=='/screen-helper':return {'nonce':'fixture'}
                    self.assertEqual(body['helper_id'],helper)
                    if path=='/screen-claim':
                        if 'backend' in body:return {'job':{'id':'fixture-id'}}
                        self.assertEqual(body['id'],'fixture-id')
                        checks.append(clock[0])
                        if len(checks)==1:return {'active':True}
                        if failure=='transport':raise OSError('fixture')
                        return {'active':False}
                    self.assertEqual(body,{'id':'fixture-id','data':None,'helper_id':helper})
                    return {}
                def capture(live,*args):
                    self.assertTrue(live())
                    clock[0]+=1.1
                    self.assertFalse(live())
                    clock[0]+=2
                    self.assertFalse(live())
                    # Even a backend that already produced a frame cannot
                    # disclose it after loss of authorization.
                    return self.image
                with patch.object(native_screen,'available',return_value=True),patch.object(native_screen,'local_request',side_effect=request),patch.object(native_screen.time,'monotonic',side_effect=lambda:clock[0]),patch.object(native_screen,'capture_jpeg',side_effect=capture):
                    native_screen.step(lambda:True,lambda:True,helper_id=helper)
                self.assertEqual(len(checks),2)

    def test_final_fresh_check_discards_fast_capture_after_revocation(self):
        checks=[]
        def request(method,path,body=None,nonce=None):
            if path=='/screen-helper':return {'nonce':'fixture'}
            if path=='/screen-claim':
                if 'backend' in body:return {'job':{'id':'fixture-id'}}
                checks.append(body)
                return {'active':len(checks)==1}
            self.assertIsNone(body['data'])
            return {}
        with patch.object(native_screen,'available',return_value=True),patch.object(native_screen,'local_request',side_effect=request),patch.object(native_screen,'capture_jpeg',return_value=self.image):
            native_screen.step(lambda:True,lambda:True,helper_id='a'*32)
        self.assertEqual(len(checks),2)

    def test_native_helper_denies_capture_without_notification(self):
        with patch.object(native_screen,'available',return_value=True),patch.object(native_screen,'local_request',side_effect=[{'nonce':'fixture'},{'job':{'id':'fixture-id'}},{}]) as request,patch.object(native_screen,'capture_jpeg') as capture:
            native_screen.step(lambda:True,lambda:False)
            capture.assert_not_called()
            self.assertEqual(request.call_args.args[2],{'id':'fixture-id','data':None})

    def test_configurable_screen_size_duration_and_output(self):
        self.s.claim(self.client)
        self.s.allow(self.client,self.workspace,None,float('inf'),MAX_SCREEN_BYTES,'eDP-1')
        grant=self.s.state(self.client)['grant']
        self.assertIsNone(grant['remaining_seconds'])
        self.assertEqual(grant['output'],'eDP-1')
        self.assertEqual(grant['max_bytes'],MAX_SCREEN_BYTES)
        sid=self.request()
        claim=self.s.claim(self.client)
        self.assertEqual(claim['output'],'eDP-1')
        self.assertEqual(claim['max_bytes'],MAX_SCREEN_BYTES)
        raw=b'\xff\xd8\xff'+b'x'*(MAX_SCREEN_BYTES-5)+b'\xff\xd9'
        encoded=base64.b64encode(raw).decode()
        self.s.complete(self.client,sid,encoded)
        self.assertEqual(base64.b64decode(self.s.result(self.client,self.workspace,sid)[1]['data']),raw)
        for bad in ('--help','../display','bad name'):
            with self.assertRaises(ValueError):self.s.allow(self.client,self.workspace,10,1000,MAX_SCREEN_BYTES,bad)
        for size in (True,0,MAX_SCREEN_BYTES+1):
            with self.assertRaises(ValueError):self.s.allow(self.client,self.workspace,10,1000,size)
        self.s.allow(self.client,self.workspace,1440,105,5*1024*1024,'DP-1')
        self.assertEqual(self.s.state(self.client)['grant']['remaining_seconds'],5)
        self.now=105
        self.assertIsNone(self.s.state(self.client)['grant'])

    def test_region_grant_and_heartbeat_are_exact_and_bounded(self):
        self.s.claim(self.client)
        for bad in (1,'true',None):
            with self.assertRaises(ValueError):
                self.s.allow(self.client,self.workspace,10,1000,region=bad)
        with self.assertRaises(ValueError):
            self.s.allow(self.client,self.workspace,10,1000,output='eDP-1',region=True)
        self.s.allow(self.client,self.workspace,10,1000,region=True)
        sid=self.request()
        self.assertIsNone(self.s.claim(self.client))
        self.assertFalse(self.s.keepalive(self.client,sid))
        self.s.select_region(self.client,sid,'select')
        claim=self.s.claim(self.client)
        self.assertTrue(claim['region'])
        for _ in range(4):
            self.now+=6
            self.assertFalse(self.s.keepalive('other',sid))
            self.assertFalse(self.s.keepalive(self.client,'other-id'))
            self.assertTrue(self.s.keepalive(self.client,sid))
        self.assertTrue(self.s.state(self.client)['grant']['region'])
        self.now+=6
        self.assertFalse(self.s.keepalive(self.client,sid))
        with self.assertRaises(ValueError):self.s.complete(self.client,sid,self.image)

    def test_region_revoke_during_picker(self):
        self.s.claim(self.client)
        self.s.allow(self.client,self.workspace,10,1000,region=True)
        sid=self.request();self.s.select_region(self.client,sid,'select');self.s.claim(self.client)
        self.assertTrue(self.s.keepalive(self.client,sid))
        self.s.revoke()
        self.assertFalse(self.s.keepalive(self.client,sid))
        with self.assertRaises(ValueError):self.s.complete(self.client,sid,self.image)

    def test_native_region_uses_local_geometry_and_exact_heartbeat(self):
        calls=[]
        def request(method,path,body=None,nonce=None):
            calls.append((path,body))
            if path=='/screen-helper':return {'nonce':'fixture'}
            if path=='/screen-claim':
                if 'backend' in body:return {'job':{'id':'fixture-id','region':True,'max_bytes':5*1024*1024}}
                self.assertEqual(body,{'id':'fixture-id'})
                return {'active':True}
            self.assertEqual(body,{'id':'fixture-id','data':self.image})
            return {}
        def pick(active):
            self.assertTrue(active())
            return '-300,20 640x480'
        with patch.object(native_screen,'available',return_value=True),patch.object(native_screen,'local_request',side_effect=request),patch.object(native_screen,'pick_region',side_effect=pick),patch.object(native_screen,'capture_jpeg',return_value=self.image) as capture:
            native_screen.step(lambda:True,lambda:True)
            self.assertEqual(capture.call_args.kwargs['geometry'],'-300,20 640x480')
            self.assertNotIn('output',capture.call_args.kwargs)
        self.assertIn(('/screen-claim',{'id':'fixture-id'}),calls)

    def test_native_region_cancel_or_revoked_never_captures_full_display(self):
        for revoked in (False,True):
            with self.subTest(revoked=revoked):
                def request(method,path,body=None,nonce=None):
                    if path=='/screen-helper':return {'nonce':'fixture'}
                    if path=='/screen-claim':
                        if 'backend' in body:return {'job':{'id':'fixture-id','region':True}}
                        return {'active':not revoked}
                    self.assertEqual(body,{'id':'fixture-id','data':None})
                    return {}
                def pick(active):
                    if revoked:self.assertFalse(active())
                    else:self.assertTrue(active())
                    raise ValueError('Selection cancelled')
                with patch.object(native_screen,'available',return_value=True),patch.object(native_screen,'local_request',side_effect=request),patch.object(native_screen,'pick_region',side_effect=pick),patch.object(native_screen,'capture_jpeg') as capture:
                    native_screen.step(lambda:True,lambda:True)
                    capture.assert_not_called()

    def test_region_geometry_rejects_options_and_invalid_dimensions(self):
        self.assertTrue(native_screen.valid_geometry('-1920,0 1920x1080'))
        for bad in (None,'--help','0,0 0x1','0,0 1x99999','1,2 3x4\n','1,2 3x4;foo','1,2 3x4 extra'):
            self.assertFalse(native_screen.valid_geometry(bad))

    def test_backend_modes_never_silently_expand_scope(self):
        for mode in ('windows','macos','x11','wayland-display'):
            with self.subTest(mode=mode):
                screen=ScreenAccess(lambda:self.now)
                screen.claim(self.client,mode)
                state=screen.state(local=True)
                self.assertEqual(state['backend'],mode)
                self.assertFalse(state['capture_modes']['region'])
                with self.assertRaises(ValueError):
                    screen.allow(self.client,self.workspace,10,1000,region=True)
                if mode!='wayland-display':
                    with self.assertRaises(ValueError):
                        screen.allow(self.client,self.workspace,10,1000,output='eDP-1')
                screen.allow(self.client,self.workspace,10,1000)
                sid=screen.request(self.client,self.workspace,'One display')['id']
                self.assertIsNone(screen.claim(self.client,'wayland'))
                self.assertEqual(screen.claim(self.client,mode)['backend'],mode)
                self.assertTrue(screen.keepalive(self.client,sid))

    def test_region_waits_for_exact_local_gesture_and_decline(self):
        self.s.claim(self.client)
        self.s.allow(self.client,self.workspace,10,1000,region=True)
        result=self.s.request(self.client,self.workspace,'Inspect selected area')
        sid=result['id']
        self.assertEqual(result['status'],'awaiting selection')
        self.assertIsNone(self.s.claim(self.client))
        with self.assertRaises(ValueError):self.s.select_region('other',sid,'select')
        with self.assertRaises(ValueError):self.s.select_region(self.client,'wrong-id','select')
        with self.assertRaises(ValueError):self.s.request(self.client,self.workspace,'Duplicate')
        self.s.select_region(self.client,sid,'decline')
        self.assertIsNone(self.s.claim(self.client))
        self.assertEqual(json.loads(self.s.result(self.client,self.workspace,sid)[0]['text'])['status'],'failed')
        for _ in range(2):
            self.now+=5;self.s.claim(self.client)
        sid=self.request()
        for _ in range(25):
            self.now+=5;self.s.claim(self.client)
        with self.assertRaises(ValueError):self.s.select_region(self.client,sid,'select')
        self.assertIsNone(self.s.claim(self.client))

    def test_same_backend_helper_cannot_take_over_an_existing_grant(self):
        a='a'*32;b='b'*32
        self.s.claim(self.client,'wayland',a)
        self.s.allow(self.client,self.workspace,10,1000)
        sid=self.request()
        self.assertIsNone(self.s.claim(self.client,'wayland',b))
        self.assertIsNone(self.s.claim(self.client,'wayland'))
        self.assertEqual(self.s.claim(self.client,'wayland',a)['id'],sid)
        self.assertFalse(self.s.keepalive(self.client,sid,b))
        self.assertFalse(self.s.release_helper(b))
        with self.assertRaises(ValueError):
            self.s.complete(self.client,sid,self.image,b)
        self.assertTrue(self.s.keepalive(self.client,sid,a))
        self.s.complete(self.client,sid,self.image,a)
        metadata=json.loads(self.s.result(self.client,self.workspace,sid)[0]['text'])
        import hashlib
        self.assertEqual(metadata['sha256'],hashlib.sha256(base64.b64decode(self.image)).hexdigest())
        self.assertTrue(self.s.release_helper(a))
        self.assertFalse(self.s.state(local=True)['helper_available'])
        self.s.claim(self.client,'wayland',b)
        with self.assertRaises(ValueError):self.s.result(self.client,self.workspace,sid)

    def test_expired_helper_never_transfers_old_grant(self):
        a='a'*32;b='b'*32
        self.s.claim(self.client,'windows',a)
        self.s.allow(self.client,self.workspace,10,1000)
        self.now+=9
        self.s.claim(self.client,'windows',b)
        self.assertIsNone(self.s.state(local=True)['grant'])
        with self.assertRaises(ValueError):self.request()

    def test_session_grant_no_per_capture_approval_bounded(self):
        helper='a'*32
        self.s.claim(self.client,'windows',helper)
        self.s.allow(self.client,self.workspace,None,1000,session=True)
        self.assertTrue(self.s.state(self.client)['grant']['session'])
        for n in range(60):
            if n:
                self.now+=5;self.s.claim(self.client,'windows',helper)
                self.now+=5;self.s.claim(self.client,'windows',helper)
            sid=self.request()
            self.assertEqual(self.s.claim(self.client,'windows',helper)['id'],sid)
            self.s.complete(self.client,sid,self.image,helper)
        self.assertEqual(self.s.state(self.client)['grant']['remaining_captures'],0)
        self.now+=5;self.s.claim(self.client,'windows',helper)
        self.now+=5;self.s.claim(self.client,'windows',helper)
        with self.assertRaises(ValueError):self.request()
        self.s.revoke()
        self.assertIsNone(self.s.state(local=True)['grant'])
        with self.assertRaises(ValueError):self.s.allow(self.client,self.workspace,10,1000,session=True)
        with self.assertRaises(ValueError):self.s.allow(self.client,self.workspace,None,1000,region=True,session=True)

    def test_pairing_offer_bound_to_exact_helper_and_revocation(self):
        self.assertIsNone(self.s.pairing_offer())
        self.s.claim(self.client,'windows','a'*32)
        offer=self.s.pairing_offer()
        self.assertEqual(offer['scope'],'primary display')
        self.s.revoke()
        self.assertFalse(self.s.accept_pairing_offer(offer,self.client,self.workspace,1000))
        offer=self.s.pairing_offer()
        self.s.release_helper('a'*32)
        self.s.claim(self.client,'windows','b'*32)
        self.assertFalse(self.s.accept_pairing_offer(offer,self.client,self.workspace,1000))
        offer=self.s.pairing_offer()
        self.assertTrue(self.s.accept_pairing_offer(offer,self.client,self.workspace,1000))
        self.assertIsNone(self.s.pairing_offer())
        self.assertFalse(self.s.accept_pairing_offer(offer,'other','other',1000))
