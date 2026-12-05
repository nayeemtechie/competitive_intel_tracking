import unittest
import tempfile
from pathlib import Path
from intel.hybrid import parse_feed, trusted
from intel.report import write_reports
class HybridTests(unittest.TestCase):
    def test_feed(self):
        xml='<rss><channel><item><title>Release</title><link>https://example.com/news</link></item><item><link>https://evil.test/</link></item></channel></rss>'
        self.assertEqual(len(parse_feed(xml,"https://example.com/",{"example.com"})),1)
    def test_atom(self):
        xml='<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Release</title><link href="/release"/></entry></feed>'
        self.assertEqual(parse_feed(xml,"https://example.com/",{"example.com"})[0]["url"],"https://example.com/release")
    def test_unsafe_xml(self):
        with self.assertRaises(ValueError): parse_feed('<!DOCTYPE x><x/>',"https://example.com",{"example.com"})
    def test_trust(self):
        self.assertFalse(trusted("https://example.com.evil.test",{"example.com"}))
        self.assertFalse(trusted("http://example.com",{"example.com"}))
    def test_report(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            write_reports({"week_start":"2026-11-27","week_end":"2026-12-03","findings":[],"coverage":[],"errors":[],"companies_attempted":["Test"],"execution_status":"partial","notice":"<script>"},out)
            self.assertIn("&lt;script&gt;",(out/"weekly-digest.html").read_text())
            self.assertTrue((out/"weekly-digest.md").exists())
