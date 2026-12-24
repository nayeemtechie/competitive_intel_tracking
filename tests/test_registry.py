import json
import unittest
from pathlib import Path
from urllib.parse import urlparse
from intel.facts import NO_ARCHITECTURE, NO_OWNER_VALUE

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
            self.assertIn(item["status"], ("approved", "retracted"))
            required = ("id", "company", "segment", "published_at", "source_url")
            if item["status"] == "approved":
                required += ("title", "summary", "maturity")
            for key in required:
                self.assertTrue(item[key])
            self.assertNotEqual(item.get("architecture"), NO_ARCHITECTURE)
            self.assertNotEqual(item.get("owner_value"), NO_OWNER_VALUE)
            self.assertEqual(urlparse(item["source_url"]).scheme, "https")

if __name__ == "__main__":
    unittest.main()
