import unittest
import json
from datetime import date
from intel.research import eligible_links, validate_item, research_vendor

class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.start=date(2026,11,27); self.end=date(2026,12,3)
        self.page={"url":"https://example.com/releases","text":"December 1, 2026: released new ranking controls for merchants.","links":[]}
        self.item={"source_id":0,"title":"Ranking controls","summary":"New controls","architecture":"Not documented","owner_value":"Merchandising control","maturity":"ga","published_at":"2026-12-01","evidence_quote":"released new ranking controls","date_quote":"December 1, 2026"}
    def test_links(self):
        html='<a href="/releases/2026">Release</a><a href="https://evil.test/releases">Other</a><a href="/releases/2026?token=x">Query</a>'
        self.assertEqual(len(eligible_links(html,"https://example.com/")),1)
    def test_validate(self):
        self.assertIsNotNone(validate_item(self.item,[self.page],self.start,self.end))
        for changes in ({"published_at":"2026-12-02"},{"evidence_quote":"unsupported feature"},{"source_id":-1},{"published_at":"2025-12-01"}):
            self.assertIsNone(validate_item({**self.item,**changes},[self.page],self.start,self.end))
    def test_review(self):
        vendor={"name":"Test","sources":[{"url":self.page["url"],"segment":"Search & Discovery"}]}
        responses=iter([json.dumps([self.item]),'{"accept":true}'])
        f,c,e=research_vendor(vendor,self.start,self.end,None,{},ask=lambda *a:next(responses),fetch=lambda *a:self.page)
        self.assertEqual(len(f),1); self.assertEqual(f[0]["status"],"draft"); self.assertFalse(e)
    def test_rejection(self):
        vendor={"name":"Test","sources":[{"url":self.page["url"],"segment":"Search & Discovery"}]}
        responses=iter([json.dumps([self.item]),'{"accept":false}'])
        f,c,e=research_vendor(vendor,self.start,self.end,None,{},ask=lambda *a:next(responses),fetch=lambda *a:self.page)
        self.assertFalse(f); self.assertFalse(e)
