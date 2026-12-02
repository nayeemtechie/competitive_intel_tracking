import unittest
import tempfile
from pathlib import Path
from monitor.collector import normalize_html, FetchResult
from monitor.store import Store

class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp.name)/"test.sqlite")
        self.url = "https://example.com/releases"
    def tearDown(self):
        self.store.close()
        self.temp.cleanup()
    def test_normalization(self):
        self.assertEqual(normalize_html("<nav>noise</nav><h1>Release</h1><p>New   feature</p><script>alert(1)</script>"),"Release\nNew feature")
    def test_baseline_change_dedup(self):
        a,b = FetchResult("Feature A"),FetchResult("Feature B")
        self.assertEqual(self.store.observe(self.url,a),"baseline")
        self.assertEqual(self.store.candidates(""),[])
        self.assertEqual(self.store.observe(self.url,a),"unchanged")
        self.assertEqual(self.store.observe(self.url,b),"changed")
        self.assertEqual(self.store.observe(self.url,b),"unchanged")
        self.assertEqual(self.store.observe(self.url,a),"changed")
        self.assertEqual(self.store.observe(self.url,b),"duplicate_change")
        self.assertEqual(len(self.store.candidates("")),2)
    def test_error_preserves_baseline(self):
        self.store.observe(self.url,FetchResult("Feature A",etag="tag"))
        self.store.record_error(self.url,"temporary failure")
        self.assertEqual(self.store.previous(self.url)["etag"],"tag")
        self.assertEqual(self.store.observe(self.url,FetchResult(None,not_modified=True)),"unchanged")
        self.assertEqual(self.store.health()[0]["status"],"ok")
        self.assertFalse(self.store.candidates(""))

if __name__ == "__main__":
    unittest.main()
