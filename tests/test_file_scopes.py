import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
import base64
import hashlib
from prototype.file_scopes import FileScopes, supported, MAX_FILE_BYTES, CHUNK_BYTES


@unittest.skipUnless(os.name=='posix' and supported(),'POSIX descriptor-based file scopes')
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
        self.assertEqual(json.loads(result[0]['text'])['sha256'],hashlib.sha256(b'print("scope-test")').hexdigest())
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
        with (self.root/'big').open('wb') as handle: handle.truncate(MAX_FILE_BYTES+1)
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

    def test_large_file_chunks_limits_and_change_detection(self):
        path=self.root/'large.bin'
        # A 100 MiB sparse fixture exercises the whole byte transfer, without
        # keeping an entire file or response in memory.
        with path.open('wb') as handle:
            handle.write(b'first-marker')
            handle.seek(MAX_FILE_BYTES-4)
            handle.write(b'last')
        direct=self.scopes.read('client-a','workspace-a',self.sid,'large.bin')
        self.assertTrue(json.loads(direct[0]['text'])['chunked'])
        version=None
        offset=0
        received=hashlib.sha256()
        count=0
        while offset is not None:
            page=self.scopes.chunk('client-a','workspace-a',self.sid,'large.bin',offset,version)
            raw=base64.b64decode(page['data'],validate=True)
            self.assertLessEqual(len(raw),CHUNK_BYTES)
            self.assertEqual(page['sha256'],hashlib.sha256(raw).hexdigest())
            received.update(raw);count+=len(raw)
            version=page['version'];offset=page['next_offset']
        expected=hashlib.sha256()
        with path.open('rb') as handle:
            for chunk in iter(lambda:handle.read(CHUNK_BYTES),b''):expected.update(chunk)
        self.assertEqual(count,MAX_FILE_BYTES)
        self.assertEqual(received.hexdigest(),expected.hexdigest())
        with self.assertRaises(ValueError):self.scopes.chunk('client-a','workspace-a',self.sid,'large.bin',CHUNK_BYTES)
        with path.open('r+b') as handle:handle.write(b'changed')
        with self.assertRaises(ValueError):self.scopes.chunk('client-a','workspace-a',self.sid,'large.bin',CHUNK_BYTES,version)
        limited=self.scopes.grant('client-a','workspace-a',str(self.root),None,float('inf'),1024*1024)
        self.assertIsNone(next(g for g in self.scopes.list('client-a') if g['id']==limited)['remaining_seconds'])
        with self.assertRaises(ValueError):self.scopes.chunk('client-a','workspace-a',limited,'large.bin')
        self.scopes.revoke(limited)
        with self.assertRaises(ValueError):self.scopes.chunk('client-a','workspace-a',limited,'src/main.py')
        for bad in (-1,True,MAX_FILE_BYTES+1):
            with self.assertRaises(ValueError):self.scopes.grant('client-a','workspace-a',str(self.root),60,5000,bad)
        for minutes in (-1,True,1441):
            with self.assertRaises(ValueError):self.scopes.grant('client-a','workspace-a',str(self.root),minutes,5000)

    def test_expired_grant_during_open_never_returns_listing_or_file(self):
        original=self.scopes._open
        for path,method in [('src/main.py',self.scopes.read),('.',self.scopes.entries)]:
            self.now=1000
            sid=self.scopes.grant('client-a','workspace-a',str(self.root),1,5000)
            def delayed(*args):
                fd=original(*args)
                self.now+=61
                return fd
            with patch.object(self.scopes,'_open',side_effect=delayed):
                with self.assertRaises(ValueError):
                    method('client-a','workspace-a',sid,path)
