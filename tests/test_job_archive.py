import os
from pathlib import Path
import tempfile
import unittest

from prototype.job_archive import JobArchive, RETENTION_SECONDS, MAX_RECORDS


@unittest.skipUnless(os.name=='posix','POSIX owner-only archive')
class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'history'
        self.resource='https://fixture.ngrok-free.dev/mcp'
        self.now=1700000000

    def open(self,resource=None):
        return JobArchive(resource or self.resource,self.root,lambda:self.now)

    def job(self,n,status='running',**extra):
        return {'id':format(n,'024x'),'workspace_id':'default','status':status,**extra}

    def test_roundtrip_and_principal_resource_isolation(self):
        jid=self.job(1)['id']
        with self.open() as a:
            a.save('paired-client',self.job(1,argv=['do-not-store'],cwd='/private',reason='private-reason',access_token='secret'))
            a.save('paired-client',self.job(1,'success',stdout='x'*20000,exit_code=0))
            p=a.root/(jid+'.json')
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            for forbidden in ('do-not-store','/private','private-reason','access_token','paired-client'):
                self.assertNotIn(forbidden,p.read_text())
        with self.open() as a:
            self.assertEqual(a.list('paired-client')['retained'],1)
            self.assertEqual(a.list('different-client')['jobs'],[])
            with self.assertRaises(ValueError):a.read('different-client',jid)
            first=a.read('paired-client',jid)
            self.assertEqual(first['status'],'success')
            self.assertEqual(first['exit_code'],0)
            self.assertEqual(len(first['stdout']),8192)
            self.assertTrue(first['stdout_has_more'])
            self.assertEqual(a.read('paired-client',jid,16384)['stdout'],'x'*3616)
        with self.open('https://other.ngrok-free.dev/mcp') as a:
            self.assertEqual(a.list('paired-client')['jobs'],[])

    def test_restart_marks_interrupted_without_replay(self):
        with self.open() as a:
            a.save('paired-client',self.job(2,'queued',request_id='request-123'))
            a.save('paired-client',self.job(3,'running',stdout='partial'))
        with self.open() as a:
            for n in (2,3):
                row=a.read('paired-client',self.job(n)['id'])
                self.assertEqual(row['status'],'interrupted')
                self.assertTrue(row['output_incomplete'])
                self.assertIsNone(row['exit_code'])
            self.assertEqual(a.read('paired-client',self.job(3)['id'])['stdout'],'partial')
            with self.assertRaises(ValueError):a.save('paired-client',self.job(3,'running'))

    def test_expiry_purge_and_bounded_retention(self):
        with self.open() as a:
            for i in range(MAX_RECORDS+2):
                self.now+=1
                a.save('paired-client',self.job(i,'success'))
            self.assertEqual(a.list('paired-client')['retained'],MAX_RECORDS)
            self.assertEqual(len(a.list('paired-client')['jobs']),32)
            self.assertEqual(a.list('paired-client')['next_offset'],32)
            with self.assertRaises(ValueError):a.read('paired-client',self.job(0)['id'])
            self.now+=RETENTION_SECONDS
            self.assertEqual(a.list('paired-client')['retained'],0)
            a.save('paired-client',self.job(1,'success'))
            a.purge()
            self.assertEqual(a.list('paired-client')['jobs'],[])
            self.assertEqual(list(a.root.glob('*.json')),[])

    def test_corruption_permissions_symlink_and_concurrent_open(self):
        with self.open() as a:
            a.save('paired-client',self.job(1,'success'))
            p=a.root/(self.job(1)['id']+'.json')
            with self.assertRaises(OSError):self.open()
        p.chmod(0o644)
        with self.assertRaises(ValueError):self.open()
        p.chmod(0o600)
        p.write_text('not-json')
        with self.assertRaises(ValueError):self.open()
        p.unlink()
        p.symlink_to(self.root/'missing')
        with self.assertRaises(OSError):self.open()

    def test_invalid_owner_and_record(self):
        with self.open() as a:
            with self.assertRaises(ValueError):a.save(None,self.job(1))
            with self.assertRaises(ValueError):a.save('paired-client',self.job(1,workspace_id='../bad'))
            a.save('paired-client',self.job(1))
            with self.assertRaises(ValueError):a.save('other-client',self.job(1,'success'))
            with self.assertRaises(ValueError):a.read('paired-client',self.job(1)['id'],True)

    def test_persistent_opt_in_and_disable(self):
        self.assertIsNone(JobArchive.open_if_enabled(self.resource,self.root))
        with self.open() as a:
            a.enable()
            a.save('paired-client',self.job(1,'success',request_id='saved-request'))
        with JobArchive.open_if_enabled(self.resource,self.root,lambda:self.now) as a:
            self.assertEqual(a.find_request('paired-client','default','saved-request'),self.job(1)['id'])
            self.assertIsNone(a.find_request('other-client','default','saved-request'))
            a.disable()
        self.assertIsNone(JobArchive.open_if_enabled(self.resource,self.root))


    def test_abandoned_temp_files_are_purged(self):
        with self.open() as a:
            orphan=a.root/'.job-fixture'
            orphan.write_text('partial private output')
            orphan.chmod(0o600)
        with self.open() as a:
            self.assertFalse(orphan.exists())
            orphan.write_text('another partial output')
            orphan.chmod(0o600)
            a.purge()
            self.assertFalse(orphan.exists())
            orphan.symlink_to(a.root/'missing')
            with self.assertRaises(ValueError):a.purge()

    def test_exact_lookup_and_unicode_pages(self):
        with self.open() as a:
            output='🌍'*65536
            a.save('paired-client',self.job(1,'success',stdout=output,stderr=output,request_id='shared-key-01'))
            a.save('paired-client',self.job(2,'success',workspace_id='b'*24,request_id='shared-key-01'))
            a.save('other-client',self.job(3,'success',request_id='shared-key-01'))
        with self.open() as a:
            self.assertEqual(a.list('paired-client',request_id='shared-key-01')['retained'],2)
            self.assertEqual(a.list('paired-client',request_id='shared-key-01',workspace_id='b'*24)['jobs'][0]['id'],self.job(2)['id'])
            self.assertEqual(a.list('other-client',request_id='shared-key-01')['retained'],1)
            self.assertEqual(a.list('paired-client',request_id='not-found-01')['jobs'],[])
            for key in ('stdout','stderr'):
                chunks=[];offset=0
                while True:
                    page=a.read('paired-client',self.job(1)['id'],offset if key=='stdout' else 0,offset if key=='stderr' else 0)
                    chunks.append(page[key])
                    self.assertEqual(page[key+'_available_chars'],65536)
                    offset=page[key+'_next_offset']
                    if not page[key+'_has_more']:break
                self.assertEqual(''.join(chunks),output)

    def test_abrupt_process_exit_releases_lock_and_marks_interrupted(self):
        import subprocess,sys
        # A separate process writes a checkpoint then exits without close().
        code="from prototype.job_archive import JobArchive; import os,sys; a=JobArchive(sys.argv[1],sys.argv[2]); a.enable(); a.save('paired-client',{'id':'a'*24,'workspace_id':'default','status':'running','request_id':'crash-test-01','stdout':'partial-output'}); os._exit(0)"
        subprocess.run([sys.executable,'-c',code,self.resource,str(self.root)],check=True,timeout=15)
        with JobArchive.open_if_enabled(self.resource,self.root) as a:
            row=a.read('paired-client','a'*24)
            self.assertEqual(row['status'],'interrupted')
            self.assertTrue(row['output_incomplete'])
            self.assertEqual(row['stdout'],'partial-output')
            self.assertIsNone(row['exit_code'])
            self.assertEqual(a.list('paired-client',request_id='crash-test-01')['retained'],1)
            with self.assertRaises(ValueError):a.save('paired-client',{'id':'a'*24,'status':'queued'})

    def test_failed_write_preserves_last_snapshot(self):
        from unittest.mock import patch
        with self.open() as a:
            a.save('paired-client',self.job(1,'running',stdout='checkpoint'))
            before=(a.root/(self.job(1)['id']+'.json')).read_bytes()
            with patch('prototype.job_archive.os.replace',side_effect=OSError('fixture')):
                with self.assertRaises(OSError):a.save('paired-client',self.job(1,'success',stdout='new'))
            self.assertEqual((a.root/(self.job(1)['id']+'.json')).read_bytes(),before)
            self.assertEqual(a.read('paired-client',self.job(1)['id'])['stdout'],'checkpoint')
