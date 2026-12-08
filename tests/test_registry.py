import json
import unittest
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]

class RegistryTests(unittest.TestCase):
    def test_coverage(self):
        vendors = json.loads((ROOT / "site/vendors.json").read_text())
        self.assertEqual(len(vendors), 29)
        self.assertEqual(len({v["name"] for v in vendors}), 29)
        for segment in ("Search & Discovery", "Content Personalization"):
            self.assertEqual(sum(segment in v["segments"] for v in vendors), 12)
        self.assertEqual(sum(v.get("source_type")=="engineering" for v in vendors),7)
        self.assertEqual(sum("Retail & Marketplace Engineering" in v["segments"] for v in vendors),4)
        self.assertEqual(sum("Adjacent Commerce Engineering" in v["segments"] for v in vendors),3)
        for vendor in vendors:
            for source in vendor["sources"]:
                self.assertIn(source["segment"], vendor["segments"])
                self.assertEqual(urlparse(source["url"]).scheme, "https")
                self.assertTrue(urlparse(source["url"]).hostname)

    def test_public_records(self):
        updates = json.loads((ROOT / "site/updates.json").read_text())
        for item in updates:
            self.assertEqual(item["status"], "approved")
            for key in ("company", "segment", "title", "summary", "published_at", "source_url", "architecture", "owner_value", "maturity"):
                self.assertTrue(item[key])
            self.assertEqual(urlparse(item["source_url"]).scheme, "https")

if __name__ == "__main__":
    unittest.main()
