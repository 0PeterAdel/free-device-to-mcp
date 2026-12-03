import os
from pathlib import Path
import tempfile
import unittest
import json
from prototype.file_scopes import FileScopes, supported, MAX_FILE_BYTES


@unittest.skipUnless(supported(),'POSIX descriptor-based file scopes')
class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()/'project'
        self.root.mkdir()
        (self.root/'src').mkdir()
        (self.root/'src'/'main.py').write_text('print("scope-test")')
        (self.root/'.env').write_text('hidden')
        self.outside=self.root.parent/'outside.txt'
        self.outside.write_text('outside')
        (self.root/'escape.txt').symlink_to(self.outside)
        (self.root/'escape-dir').symlink_to(self.root.parent,target_is_directory=True)
        os.link(self.outside,self.root/'hardlink.txt')
        os.mkfifo(self.root/'pipe')
        self.now=1000
        self.scopes=FileScopes(lambda:self.now)
        self.sid=self.scopes.grant('client-a','workspace-a',str(self.root),5,5000)

    def test_list_and_read(self):
        rows=self.scopes.entries('client-a','workspace-a',self.sid)['entries']
        self.assertEqual([r['name'] for r in rows],['src'])
        result=self.scopes.read('client-a','workspace-a',self.sid,'src/main.py')
        self.assertEqual(result[1]['resource']['text'],'print("scope-test")')
        self.assertEqual(json.loads(result[0]['text'])['path'],'src/main.py')
        self.assertEqual(self.scopes.list('client-a')[0]['root'],'project')
        self.assertEqual(self.scopes.list(local=True)[0]['root'],str(self.root))

    def test_escape_special_and_wrong_principal(self):
        for path in ('../outside.txt','/etc/passwd','.env','escape.txt','escape-dir/outside.txt','hardlink.txt','pipe','src/../.env','src'):
            with self.subTest(path=path),self.assertRaises((ValueError,OSError)):
                self.scopes.read('client-a','workspace-a',self.sid,path)
        for client,workspace in [('client-b','workspace-a'),('client-a','workspace-b')]:
            with self.assertRaises(ValueError):self.scopes.read(client,workspace,self.sid,'src/main.py')
        self.assertEqual(self.scopes.list('client-b'),[])

    def test_size_expiry_revocation_and_replaced_root(self):
        (self.root/'big').write_bytes(b'x'*(MAX_FILE_BYTES+1))
        with self.assertRaises(ValueError):self.scopes.read('client-a','workspace-a',self.sid,'big')
        self.now+=301
        self.assertEqual(self.scopes.list('client-a'),[])
        with self.assertRaises(ValueError):self.scopes.read('client-a','workspace-a',self.sid,'src/main.py')
        self.sid=self.scopes.grant('client-a','workspace-a',str(self.root),5,5000)
        self.root.rename(self.root.with_name('old'))
        self.root.mkdir()
        (self.root/'file.txt').write_text('replacement')
        with self.assertRaises(ValueError):self.scopes.read('client-a','workspace-a',self.sid,'file.txt')
        self.scopes.revoke(self.sid)
        self.assertEqual(self.scopes.list('client-a'),[])
