import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from intel import private_bundle as pb

ROOT=Path(__file__).resolve().parents[1]
KEY="correct horse battery staple"

class PrivateBundleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.dir=Path(tmp.name)
        (self.dir/"in/sub").mkdir(parents=True);(self.dir/"in/digest.json").write_text("SECRET DRAFT "*50);(self.dir/"in/sub/x.json").write_text("{}")
        self.enc=self.dir/"out/digest.enc"
    def test_round_trip_from_github_zip(self):
        self.assertEqual(pb.seal(self.dir/"in",self.enc,KEY),2)
        self.assertNotIn(b"SECRET",self.enc.read_bytes())
        z=self.dir/"digest.zip"
        with zipfile.ZipFile(z,"w") as f: f.write(self.enc,"digest.enc")
        for n,source in enumerate((z,self.enc)):
            out=pb.unseal(source,self.dir/str(n),KEY)
            self.assertEqual((out/"digest.json").read_text(),"SECRET DRAFT "*50);self.assertTrue((out/"sub/x.json").is_file())
    def test_wrong_or_weak_passphrase_and_empty_folder(self):
        for weak in (None,"","short"):
            with self.assertRaises(ValueError): pb.seal(self.dir/"in",self.enc,weak)
        self.assertFalse(self.enc.exists())
        pb.seal(self.dir/"in",self.enc,KEY)
        with self.assertRaises(ValueError): pb.unseal(self.enc,self.dir/"bad","not the right passphrase")
        (self.dir/"empty").mkdir()
        with self.assertRaises(ValueError): pb.seal(self.dir/"empty",self.enc,KEY)
    def test_workflows_only_upload_encrypted_files(self):
        for p in (ROOT/".github/workflows").glob("*.yml"):
            text=p.read_text()
            for block in text.split("actions/upload-artifact@")[1:]:
                self.assertRegex(re.search(r"path: (.+)",block)[1],r"^sealed/[a-z-]+\.enc$",p.name)
