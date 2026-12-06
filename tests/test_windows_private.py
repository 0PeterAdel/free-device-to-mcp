"""Native Windows storage tests; use synthetic state only, never real user secrets."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from prototype import windows_private as wp
from prototype.client_registry import ClientRegistry
from prototype.oauth_sessions import OAuthSessions
from prototype.job_archive import JobArchive, RETENTION_SECONDS


@unittest.skipUnless(os.name=='nt','Native Windows API tests')
class WindowsPrivateTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(wp.available(),'Native Windows APIs required')
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.origin='https://fixture.ngrok-free.dev'
        self.cid='a'*43
        self.record={'redirect_uris':['https://chatgpt.com/connector_platform_oauth_redirect'],
                     'method':'none','secret':None,'grants':['authorization_code','refresh_token']}
        now=int(time.time())
        self.session={'provider':'chatgpt','access':'1'*64,'access_exp':now+600,
                      'refresh':'2'*64,'expires':now+3600}

    def test_registry_encrypted_exclusive_and_reopen(self):
        root=self.root/'registry'
        registry=ClientRegistry(self.origin,root)
        try:
            registry.remember(self.cid,self.record)
            raw=registry.path.read_bytes()
            self.assertTrue(raw.startswith(b'FMCW1\0'))
            self.assertNotIn(self.cid.encode(),raw)
            with self.assertRaises(ValueError):ClientRegistry(self.origin,root)
        finally:registry.close()
        registry=ClientRegistry(self.origin,root)
        try:self.assertEqual(registry.clients,{self.cid:self.record})
        finally:registry.close()

    def test_sessions_atomic_rotation_revocation_and_no_startup_grant(self):
        root=self.root/'sessions'
        store=OAuthSessions(self.origin,root)
        try:
            store.replace(self.cid,self.session)
            before=store.path.read_bytes()
            self.assertNotIn(self.session['refresh'].encode(),before)
            store.set_startup_access({self.cid},30)
            self.assertTrue(store.startup_access['expires_at']>time.time())
            before=store.path.read_bytes()
            with patch('prototype.windows_private.os.replace',side_effect=OSError('fixture')):
                with self.assertRaises(OSError):store.replace(self.cid,{**self.session,'refresh':'3'*64})
            self.assertEqual(store.path.read_bytes(),before)
            self.assertEqual(store.records[self.cid],self.session)
            store.replace(self.cid,{**self.session,'refresh':'3'*64})
        finally:store.close()
        store=OAuthSessions(self.origin,root)
        try:
            self.assertEqual(store.records[self.cid]['refresh'],'3'*64)
            self.assertEqual(store.startup_access['clients'],[self.cid])
            self.assertEqual(store.startup_access['minutes'],30)
            store.replace(self.cid)
            self.assertIsNone(store.startup_access)
        finally:store.close()
        store=OAuthSessions(self.origin,root)
        try:self.assertEqual(store.records,{})
        finally:store.close()

    def test_dpapi_binding_corruption_and_acl(self):
        root=wp.directory(self.root/'state')
        a=root/'first';b=root/'second'
        wp.write(a,'purpose',b'private fixture',100)
        self.assertEqual(wp.read(a,'purpose',100),b'private fixture')
        with self.assertRaises(ValueError):wp.read(a,'other',100)
        wp.write(b,'purpose',b'other',100)
        b.write_bytes(a.read_bytes())
        with self.assertRaises(ValueError):wp.read(b,'purpose',100)
        before=a.read_bytes()
        a.write_bytes(before[:8])
        with self.assertRaises(ValueError):wp.read(a,'purpose',100)
        self.assertEqual(a.read_bytes(),before[:8])
        # Additional ACE is rejected without using pywin32 or weakening the ACL.
        result=subprocess.run(['icacls.exe',str(a),'/grant','*S-1-1-0:(R)'],capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        with self.assertRaises(ValueError):wp.check(a)

    def test_existing_pywin32_envelope_interoperability(self):
        # Optional test-only dependency; core suite also runs without it.
        try:import win32crypt
        except ImportError:self.skipTest('Legacy interoperability test only')
        root=wp.directory(self.root/'compat');path=root/'state'
        old=b'legacy synthetic fixture'
        wp.write(path,'fixture',b'new synthetic fixture',100)
        blob=path.read_bytes()
        self.assertEqual(win32crypt.CryptUnprotectData(blob[6:],wp._entropy('fixture',path.name),None,None,1)[1],b'new synthetic fixture')
        path.write_bytes(b'FMCW1\0'+win32crypt.CryptProtectData(old,'FreeMCP private state',wp._entropy('fixture',path.name),None,None,1))
        self.assertEqual(wp.read(path,'fixture',100),old)

    def test_hardlink_and_junction_rejected(self):
        root=wp.directory(self.root/'state')
        a=root/'first';wp.write(a,'purpose',b'fixture',100)
        link=root/'hardlink';os.link(a,link)
        with self.assertRaises(ValueError):wp.read(a,'purpose',100)
        link.unlink()
        # mklink /J normally requires no administrator privilege.
        target=self.root/'target';target.mkdir()
        junction=root/'junction'
        result=subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(junction),str(target)],
                              capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        try:
            with self.assertRaises(ValueError):wp.directory(junction/'child')
        finally:junction.rmdir()

    def test_archive_crash_recovery_retention_purge(self):
        root=self.root/'history';resource=self.origin+'/mcp'
        self.assertIsNone(JobArchive.open_if_enabled(resource,root))
        code=("from prototype.job_archive import JobArchive; import os,sys; "
              "a=JobArchive(sys.argv[1],sys.argv[2]); a.enable(); "
              "a.save('fixture-client',{'id':'a'*24,'status':'running','request_id':'request-123','stdout':'partial fixture'}); "
              "os._exit(0)")
        subprocess.run([sys.executable,'-c',code,resource,str(root)],check=True,timeout=30)
        with JobArchive.open_if_enabled(resource,root) as archive:
            row=archive.read('fixture-client','a'*24)
            self.assertEqual(row['status'],'interrupted')
            self.assertTrue(row['output_incomplete'])
            self.assertEqual(row['stdout'],'partial fixture')
            self.assertNotIn(b'partial fixture',(archive.root/('a'*24+'.json')).read_bytes())
            self.assertEqual(archive.find_request('fixture-client','default','request-123'),'a'*24)
            with self.assertRaises(ValueError):archive.read('other','a'*24)
            with self.assertRaises(ValueError):JobArchive(resource,root)
            with self.assertRaises(ValueError):archive.save('fixture-client',{'id':'a'*24,'status':'queued'})
            archive.clock=lambda:time.time()+RETENTION_SECONDS+1
            self.assertEqual(archive.list('fixture-client')['retained'],0)
            archive.disable()
        self.assertIsNone(JobArchive.open_if_enabled(resource,root))
