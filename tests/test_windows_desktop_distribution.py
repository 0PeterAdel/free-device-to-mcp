"""Offline release selection and integrity tests. No downloaded executable runs."""
import hashlib
import json
import tempfile
from pathlib import Path
import unittest
from unittest import mock
from prototype import windows_desktop as d

class DesktopDistributionTests(unittest.TestCase):
    def test_architecture(self):
        self.assertEqual(d.architecture({'PROCESSOR_ARCHITEW6432':'AMD64','PROCESSOR_ARCHITECTURE':'x86'}),'win-x64')
        self.assertEqual(d.architecture({},'ARM64'),'win-arm64')
        self.assertEqual(d.architecture({},'x86'),'win-x86')
        self.assertIsNone(d.architecture({},'unknown'))

    def test_pin_and_corruption(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'windows').mkdir();f=root/'windows'/'desktop-packages.json'
            payload=b'fixture';sha=hashlib.sha256(payload).hexdigest()
            data={'schema':1,'tag':'windows-desktop-v1','packages':{'win-x64':{'size':len(payload),'sha256':sha}}}
            f.write_text(json.dumps(data));spec=d.package_spec(root,'win-x64')
            self.assertEqual(spec['url'],d.RELEASE+'windows-desktop-v1/FreeMCP.Desktop-win-x64.exe')
            exe=root/'fake.exe';exe.write_bytes(payload)
            self.assertTrue(d.valid_package(exe,spec))
            exe.write_bytes(b'corrupt');self.assertFalse(d.valid_package(exe,spec))
            self.assertIsNone(d.package_spec(root,'win-arm64'))
            data['tag']='../../bad';f.write_text(json.dumps(data))
            self.assertIsNone(d.package_spec(root,'win-x64'))

    def test_missing_manifest_no_download(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(d,'package_spec',return_value=None), mock.patch.object(d,'fetch_package') as fetch:
            self.assertIsNone(d.launch_native(folder,'python',None,60));fetch.assert_not_called()

    def test_corrupt_download_never_replaces_cache(self):
        import io
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'exe';path.write_bytes(b'old')
            good=b'expected';spec={'size':len(good),'sha256':hashlib.sha256(good).hexdigest(),'url':d.RELEASE+'windows-desktop-v1/FreeMCP.Desktop-win-x64.exe'}
            with mock.patch.object(d.urllib.request,'build_opener',return_value=SimpleNamespace(open=lambda *args,**kwargs:io.BytesIO(b'incorrect'))):
                with self.assertRaises(d.PackageError):d.fetch_package(path,spec)
            self.assertEqual(path.read_bytes(),b'old')
            self.assertEqual(list(Path(folder).iterdir()),[path])
            with mock.patch.object(d.urllib.request,'build_opener',return_value=SimpleNamespace(open=lambda *args,**kwargs:io.BytesIO(good))):
                d.fetch_package(path,spec)
            self.assertTrue(d.valid_package(path,spec))

    def test_redirect_allowlist(self):
        handler=d.ReleaseRedirect()
        req=d.urllib.request.Request(d.RELEASE+'windows-desktop-v1/FreeMCP.Desktop-win-x64.exe')
        for url in ('http://release-assets.githubusercontent.com/a','https://evil.example/a','https://release-assets.githubusercontent.com:444/a'):
            with self.assertRaises(d.PackageError):handler.redirect_request(req,None,302,'',{},url)
        self.assertIsNotNone(handler.redirect_request(req,None,302,'',{},'https://release-assets.githubusercontent.com/a'))
