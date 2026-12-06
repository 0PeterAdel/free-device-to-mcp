import base64
import unittest
from pathlib import Path
from unittest.mock import patch
import portable_screen as p


class PortableScreenTests(unittest.TestCase):
    def test_backend_does_not_treat_xwayland_as_x11(self):
        self.assertEqual(p.backend('win32',{}),'windows')
        self.assertEqual(p.backend('darwin',{}),'macos')
        self.assertEqual(p.backend('linux',{'DISPLAY':':0','XDG_SESSION_TYPE':'x11'}),'x11')
        self.assertIsNone(p.backend('linux',{'DISPLAY':':0','WAYLAND_DISPLAY':'wayland-0','XDG_SESSION_TYPE':'wayland'}))
        self.assertIsNone(p.backend('linux',{'DISPLAY':':0'}))
        self.assertIsNone(p.backend('linux',{}))

    def test_mac_permission_denied_never_invokes_capture(self):
        with patch.object(p,'backend',return_value='macos'),patch.object(p,'mac_permission',return_value=False),patch.object(p.subprocess,'run') as run:
            self.assertFalse(p.available('macos'))
            with self.assertRaises(ValueError):p.capture_bounded('macos',p.DEFAULT_BYTES)
            run.assert_not_called()

    def test_mac_fixed_command_and_private_temp_cleanup(self):
        raw=b'\xff\xd8\xfffixture\xff\xd9'
        paths=[]
        def run(argv,**kwargs):
            self.assertEqual(argv[:-1],['/usr/sbin/screencapture','-x','-m','-t','jpg'])
            target=Path(argv[-1]);paths.append(target)
            target.write_bytes(raw)
            return type('Result',(),{'returncode':0})()
        with patch.object(p,'backend',return_value='macos'),patch.object(p,'available',return_value=True),patch.object(p.subprocess,'run',side_effect=run):
            self.assertEqual(base64.b64decode(p.capture_bounded('macos',p.DEFAULT_BYTES)),raw)
        self.assertFalse(paths[0].parent.exists())

    def test_step_only_captures_exact_granted_backend_and_checks_revocation(self):
        for job_patch,active,expected in [({},True,True),({'region':True},True,False),({'output':'eDP-1'},True,False),({'backend':'macos'},True,False),({},False,False)]:
            with self.subTest(job=job_patch,active=active):
                calls=[]
                def request(method,path,body=None,nonce=None):
                    if path=='/screen-helper':return {'nonce':'fixture'}
                    if path=='/screen-claim' and 'backend' in body:
                        self.assertEqual(body,{'backend':'windows'})
                        return {'job':{'id':'fixture-id','backend':'windows','region':False,'output':None,**job_patch}}
                    if path=='/screen-claim':return {'active':active}
                    calls.append(body);return {}
                def capture(*_):
                    return 'encoded-fixture'
                with patch.object(p,'capture_bounded') as mock:
                    p.step('windows',lambda:True,request=request,capture=capture if expected else mock)
                    mock.assert_not_called()
                self.assertEqual(calls,[{'id':'fixture-id','data':'encoded-fixture' if expected else None}])

    def test_step_discards_frame_if_revoked_after_capture(self):
        replies=iter([{'nonce':'fixture'},{'job':{'id':'id','backend':'x11'}},{'active':True},{'active':False}])
        completed=[]
        def request(method,path,body=None,nonce=None):
            if path=='/screen-result':
                completed.append(body);return {}
            return next(replies)
        p.step('x11',lambda:True,request=request,capture=lambda *_:'frame')
        self.assertEqual(completed,[{'id':'id','data':None}])

    def test_portable_helper_sends_instance_id_with_every_operation(self):
        helper='a'*32
        replies=iter([{'nonce':'fixture'},{'job':{'id':'id','backend':'x11'}},{'active':True},{'active':True},{}])
        seen=[]
        def request(method,path,body=None,nonce=None):
            if method=='POST':seen.append(body)
            return next(replies)
        p.step('x11',lambda:True,request=request,capture=lambda *_:'frame',helper_id=helper)
        self.assertEqual(len(seen),4)
        self.assertTrue(all(x['helper_id']==helper for x in seen))

    def test_windows_capture_uses_primary_screen_without_focus(self):
        from io import BytesIO
        class FixtureImage:
            size=(800,600)
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def convert(self,mode):return self
            def save(self,buffer,**kw):buffer.write(b'\xff\xd8\xfffixture\xff\xd9')
            def close(self):pass
        from unittest.mock import Mock
        grab=Mock(return_value=FixtureImage())
        with patch.object(p,'backend',return_value='windows'),patch.object(p,'available',return_value=True):
            self.assertEqual(p.capture_frame('windows',p.DEFAULT_BYTES,grab),b'\xff\xd8\xfffixture\xff\xd9')
        grab.assert_called_once_with(all_screens=False)

    def test_windows_default_helper_is_local_interactive_only(self):
        import start
        self.assertTrue(start.default_windows_screen_helper('nt',False,False))
        self.assertFalse(start.default_windows_screen_helper('nt',True,False))
        self.assertFalse(start.default_windows_screen_helper('nt',False,True))
        self.assertFalse(start.default_windows_screen_helper('posix',False,False))
