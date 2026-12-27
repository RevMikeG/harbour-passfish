import hashlib
import io
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"backend"))
import cli_install as c

class Response(io.BytesIO):
    status=200
    def geturl(self):
        return c.URL

class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=pathlib.Path(self.temp.name)/"cli"/"pass-cli"
        self.path.parent.mkdir(mode=0o700)
        self.data=b"synthetic binary for testing"
        digest=patch.object(c,"SHA256",hashlib.sha256(self.data).hexdigest())
        digest.start()
        self.addCleanup(digest.stop)
        c._CACHE.clear()
        self.addCleanup(c._CACHE.clear)

    def install(self,data):
        opener=Mock()
        opener.open.return_value=Response(data)
        with patch.object(c.platform,"machine",return_value="aarch64"), patch.object(c.urllib.request,"build_opener",return_value=opener):
            c.install(self.path)

    def test_install_verified_bytes(self):
        self.install(self.data)
        self.assertEqual(self.path.read_bytes(),self.data)
        self.assertEqual(self.path.stat().st_mode&0o777,0o700)
        self.assertTrue(c.verify(self.path))
        self.path.write_bytes(b"modified")
        self.assertFalse(c.verify(self.path))

    def test_corrupt_download_preserves_file(self):
        self.path.write_bytes(b"unverified old binary")
        with self.assertRaisesRegex(RuntimeError,"checksum"):
            self.install(b"corrupt")
        self.assertEqual(self.path.read_bytes(),b"unverified old binary")
        self.assertEqual(list(self.path.parent.iterdir()),[self.path])

    def test_unsafe_permissions_and_symlink(self):
        self.install(self.data)
        self.path.chmod(0o770)
        self.assertFalse(c.verify(self.path))
        self.path.chmod(0o700)
        renamed=self.path.with_name("other")
        self.path.rename(renamed)
        self.path.symlink_to(renamed)
        self.assertFalse(c.verify(self.path))

    def test_architecture_check(self):
        with patch.object(c.platform,"machine",return_value="x86_64"):
            with self.assertRaisesRegex(RuntimeError,"architecture"):
                c.install(self.path)
        self.assertFalse(self.path.exists())
