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

    def test_malformed_links_do_not_abort(self):
        html='<a href="https://[bad/releases">Bad</a><a href="/releases/2026">Good</a>'
        self.assertEqual(len(eligible_links(html,"https://example.com/")),1)

    def test_diagnostic_does_not_leak(self):
        from intel.research import diagnostic
        self.assertEqual(diagnostic(ValueError("secret-value"),"source_fetch")["reason"],"Unexpected value; inspect stage and source configuration")
        self.assertEqual(diagnostic(ValueError("Insufficient extracted content"),"source_fetch")["reason"],"Insufficient extracted content")

    def test_failed_source_stage(self):
        vendor={"name":"Test","sources":[{"url":self.page["url"],"segment":"Search & Discovery"}]}
        def fail(*args):
            raise ValueError("Insufficient extracted content")
        f,c,e=research_vendor(vendor,self.start,self.end,None,{},fetch=fail)
        self.assertFalse(f)
        self.assertEqual(e[0]["stage"],"source_fetch")
        self.assertEqual(e[0]["reason"],"Insufficient extracted content")

    def test_vendor_selection(self):
        from intel.research import select_vendors
        vendors=[{"name":"Coveo"},{"name":"Algolia"},{"name":"Dynamic Yield"}]
        for name in ("coveo","COVEO"," Coveo "):
            self.assertEqual(select_vendors(vendors,[name]),[vendors[0]])
        self.assertEqual(select_vendors(vendors,["dynamic   yield"]),[vendors[2]])
        self.assertEqual(select_vendors(vendors,["coveo","ALGOLIA"]),vendors[:2])
        self.assertEqual(select_vendors(vendors,[]),vendors)
        self.assertEqual(select_vendors(vendors,[" "]),vendors)
        with self.assertRaisesRegex(ValueError,"Valid companies: Coveo"):
            select_vendors(vendors,["unknown"])
