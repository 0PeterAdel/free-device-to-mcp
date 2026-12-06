import os
from pathlib import Path
import tempfile
import unittest
from prototype.file_scopes import FileScopes,supported,CHUNK_BYTES

@unittest.skipUnless(supported(),'Supported native filesystem')
class UnifiedFullFiles(unittest.TestCase):
    def test_multiple_projects_hidden_files_paging_chunks_and_revocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            a=root/'Project A';b=root/'Project B';a.mkdir();b.mkdir()
            (a/'.hidden').write_text('synthetic')
            (b/'large.bin').write_bytes(b'x'*(1024*1024+1))
            for i in range(105):(b/str(i)).touch()
            s=FileScopes();sid=s.grant('a','w','*',None,float('inf'))
            self.assertTrue(s.list('a')[0]['full_access'])
            self.assertEqual(s.read('a','w',sid,str(a/'.hidden'))[1]['resource']['text'],'synthetic')
            self.assertIn('.hidden',[x['name'] for x in s.entries('a','w',sid,str(a))['entries']])
            page=s.entries('a','w',sid,str(b))
            self.assertEqual(len(page['entries']),100)
            self.assertEqual(len(s.entries('a','w',sid,str(b),page['next_offset'])['entries']),6)
            chunk=s.chunk('a','w',sid,str(b/'large.bin'))
            self.assertEqual(chunk['next_offset'],CHUNK_BYTES)
            with self.assertRaises(ValueError):s.read('b','w',sid,str(a/'.hidden'))
            with self.assertRaises(ValueError):s.read('a','other',sid,str(a/'.hidden'))
            with self.assertRaises(ValueError):s.read('a','w',sid,'relative.txt')
            self.assertTrue(s.entries('a','w',sid)['entries'])
            s.revoke(sid)
            with self.assertRaises(ValueError):s.read('a','w',sid,str(a/'.hidden'))

    @unittest.skipUnless(os.name=='posix','POSIX ordinary-file safety')
    def test_scoped_grant_does_not_expand_and_special_files_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();project=root/'project';project.mkdir()
            target=root/'fixture';target.write_text('synthetic')
            (project/'alias').symlink_to(target)
            os.mkfifo(project/'pipe')
            now=[100]
            s=FileScopes(lambda:now[0])
            narrow=s.grant('a','w',str(project),5,1000)
            self.assertFalse(s.list('a')[0]['full_access'])
            with self.assertRaises(ValueError):s.read('a','w',narrow,str(target))
            broad=s.grant('a','w','*',1,1000)
            self.assertEqual(s.read('a','w',broad,str(target))[1]['resource']['text'],'synthetic')
            for path in (str(project/'alias'),str(project/'pipe'),'/dev/null',str(project)+'/../fixture'):
                with self.subTest(path=path),self.assertRaises((ValueError,OSError)):s.read('a','w',broad,path)
            now[0]=161
            with self.assertRaises(ValueError):s.read('a','w',broad,str(target))
            self.assertEqual(len(s.list('a')),1)
