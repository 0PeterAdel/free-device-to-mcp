import os
from pathlib import Path
import tempfile
import unittest
from prototype.file_scopes import FileScopes,windows_path,CHUNK_BYTES

@unittest.skipUnless(os.name=='nt','Native Windows full-file grant')
class WindowsFullFiles(unittest.TestCase):
    def test_full_grant_hidden_nested_chunk_and_revoke(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();project=root/'Project One';project.mkdir()
            (project/'.hidden').write_text('fixture',encoding='utf-8')
            (project/'large.bin').write_bytes(b'x'*(1024*1024+1))
            scopes=FileScopes();sid=scopes.grant('a','w','*',None,float('inf'))
            self.assertTrue(scopes.list('a')[0]['windows_full'])
            self.assertTrue(any(x['name']==project.anchor for x in scopes.entries('a','w',sid)['entries']))
            self.assertIn('.hidden',[x['name'] for x in scopes.entries('a','w',sid,str(project))['entries']])
            self.assertEqual(scopes.read('a','w',sid,str(project/'.hidden'))[1]['resource']['text'],'fixture')
            page=scopes.chunk('a','w',sid,str(project/'large.bin'))
            self.assertEqual(page['next_offset'],CHUNK_BYTES)
            with self.assertRaises(ValueError):scopes.read('b','w',sid,str(project/'.hidden'))
            for bad in ('NUL','C:\\NUL.txt','\\\\.\\pipe\\fixture','C:\\test.txt:stream','\\\\server\\share\\file'):
                with self.subTest(bad=bad),self.assertRaises(ValueError):windows_path(bad,False)
            scopes.revoke(sid)
            with self.assertRaises(ValueError):scopes.read('a','w',sid,str(project/'.hidden'))
    def test_paged_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            for i in range(105):(root/str(i)).touch()
            s=FileScopes();sid=s.grant('a','w','*',None,float('inf'))
            one=s.entries('a','w',sid,str(root));two=s.entries('a','w',sid,str(root),one['next_offset'])
            self.assertEqual(len(one['entries'])+len(two['entries']),105)
            self.assertIsNone(two['next_offset'])
