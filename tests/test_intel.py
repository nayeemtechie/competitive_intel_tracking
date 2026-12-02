import unittest
import json
from datetime import date
from intel.weekly import parse_items
class IntelTests(unittest.TestCase):
    def test_evidence_and_date(self):
        candidate={"diff":"+Released 2026-12-01: new ranking option","companies":["Algolia"],"url":"https://example.com","detected_at":"2026-12-02"}
        item={"title":"Ranking option","summary":"New option","architecture":"Unknown","owner_value":"Ranking control","maturity":"GA","published_at":"2026-12-01","evidence_quote":"Released 2026-12-01"}
        args=(candidate,date(2026,11,25),date(2026,12,2))
        self.assertEqual(len(parse_items(json.dumps([item]),*args)),1)
        item["evidence_quote"]="invented quote unsupported"
        self.assertEqual(parse_items(json.dumps([item]),*args),[])
