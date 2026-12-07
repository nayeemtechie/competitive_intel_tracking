import json
from tests_review_helper import mock_review
import unittest
from datetime import date,timedelta
from intel.discovery import clean_url,rank_links,article_links,search_prompt
from intel.evidence import extract_records
from intel.hybrid import ROOT,run_vendor
class DiscoveryTests(unittest.TestCase):
    def test_tracking(self):
        self.assertEqual(clean_url("https://example.com/news?a=1&utm_source=openai&a=2#x"),"https://example.com/news?a=1&a=2")
        self.assertIsNone(clean_url("https://user@example.com/news"))
    def test_rank(self):
        links=[{"url":"https://example.com/blog","label":"Blog"},{"url":"https://example.com/blog/introducing-new-product","label":"Introducing product"},{"url":"https://example.com/blog/introducing-new-product?utm_source=x","label":"Product"},{"url":"https://evil.test/blog/launch","label":"Launch"}]
        r=rank_links(links,{"example.com"})
        self.assertEqual(len(r),2);self.assertIn("introducing",r[0]["url"])
    def test_cross_host_articles(self):
        html='<a href="https://docs.example.com/changelog/release-2025-01">Release</a><a href="https://bad.test/launch">Launch</a>'
        self.assertEqual(len(article_links(html,"https://example.com/",{"example.com","docs.example.com"})),1)
    def test_prompt(self):
        self.assertIn("site:example.com",search_prompt("Vendor","2025-01-01","2025-01-07",{"example.com"},True))
    def test_five_known_release_fixtures(self):
        for c in json.loads((ROOT/"config/benchmarks.json").read_text()):
            with self.subTest(company=c["company"]):
                d=date.fromisoformat(c["date"])
                records=extract_records(c["url"],c["markup"],d-timedelta(days=6),d)
                self.assertTrue(records)
                self.assertTrue(any(all(k.casefold() in x["text"].casefold() for k in c["keywords"]) for x in records))
                self.assertFalse(extract_records(c["url"],c["markup"],d+timedelta(days=1),d+timedelta(days=7)))
    def test_fallback_discovery_end_to_end(self):
        c=json.loads((ROOT/"config/benchmarks.json").read_text())[0]
        d=date.fromisoformat(c["date"]); root="https://www.algolia.com/blog/"
        vendor={"name":"Algolia","segments":["Search & Discovery"],"sources":[{"segment":"Search & Discovery","url":root}]}
        cfg={"alternatives":{},"max_pages_per_source":4,"max_search_calls_per_vendor":2,"search_preflight":{"status":"ok"}}
        def search(v,s,e,hosts,cfg,usage):
            return [{"url":c["url"]+"?utm_source=openai" if cfg.get("fallback_search") else root,"label":"Search result"}]
        def fetch(collector,url,hosts):
            return {"url":url,"text":"example content","links":[],"feeds":[],"evidence":extract_records(url,c["markup"]) if url==c["url"] else []}
        def ask(system,prompt,config):
            data=json.loads(prompt)
            if "links" in data: return '{"followups":[]}'
            if "evidence" in data:
                return json.dumps([{"evidence_id":data["evidence"][0]["evidence_id"],"title":"NeuralSearch Presets","summary":"Configurable blending","architecture":"Keyword and semantic search","owner_value":"Simpler configuration","maturity":"enhancement"}])
            return mock_review(data)
        trace=[]
        f,h,e=run_vendor(vendor,d-timedelta(days=6),d,None,{},cfg,[],trace,[],ask,fetch,search)
        self.assertEqual(len(f),1); self.assertEqual(f[0]["source_url"],c["url"])
        self.assertTrue(any(x["stage"]=="fallback_search" for x in trace))
        self.assertEqual(len(h),2)
