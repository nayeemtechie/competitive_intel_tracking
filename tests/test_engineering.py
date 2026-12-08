import json
import unittest
from datetime import date
from intel.engineering import medium_scope,technology_topics,engineering_relevant,ENGINEERING_SEGMENTS
from intel.discovery import irrelevant,rank_links
from intel.facts import research_facts
from intel.spans import evidence_spans
from intel.hybrid import run_vendor,ROOT

class EngineeringTests(unittest.TestCase):
    def test_medium_scope(self):
        pubs={"walmartglobaltech"}
        for u in ("https://medium.com/feed/walmartglobaltech","https://medium.com/walmartglobaltech/search-ranking-ab12"):
            self.assertTrue(medium_scope(u,pubs))
        for u in ("https://medium.com/feed/airbnb-engineering","https://medium.com/@someone/post","https://medium.com/walmartglobaltech-other/post","https://medium.com/walmartglobaltech/../other","https://medium.com/walmartglobaltech%2Fother/post","https://medium.com/walmartglobaltech/about"):
            self.assertFalse(medium_scope(u,pubs),u)
        self.assertFalse(medium_scope("https://medium.com/walmartglobaltech/post",set()))
    def test_engineering_paths_not_jobs(self):
        for u in ("https://careersatdoordash.com/engineering-blog/improving-search-relevance/","https://www.aboutwayfair.com/careers/tech-blog/improving-product-ranking"):
            self.assertFalse(irrelevant(u))
            self.assertTrue(rank_links([{"url":u,"label":"Search relevance"}],{u.split("/")[2]}))
        self.assertTrue(irrelevant("https://www.aboutwayfair.com/careers/jobs"))
    def test_taxonomy_and_relevance(self):
        self.assertTrue(engineering_relevant("Machine learning improves grocery search relevance."))
        self.assertIn("Search & Retrieval",technology_topics("Semantic search and reranking"))
        self.assertFalse(engineering_relevant("Employee volunteering and corporate culture"))
        self.assertFalse(engineering_relevant("Migrating an internal API gateway"))
    def test_evidence_first_engineering(self):
        r={"evidence_id":"eng","source_url":"https://shopify.engineering/search-ranking","published_at":"2026-12-01","date_quote":"December 1, 2026","date_origin":"visible_date_heading","article_verified":True,"article_body_chars":300,"text":"December 1, 2026\nCommerce search ranking\nWe tested a machine learning reranking model for commerce search ranking."}
        spans=evidence_spans(r)
        def ask(system,prompt,config):
            d=json.loads(prompt)
            if "claims" in d:
                return json.dumps({"decisions":[{"claim_id":c["claim_id"],"accepted":True,"reason":"supported"} for c in d["claims"]]})
            self.assertIn("engineering organizations",system)
            return json.dumps({"results":[{"evidence_id":"eng","status":"findings_extracted","reason_code":"none","reason":"","span_ids":[],"findings":[{"evidence_id":"eng","claims":[{"kind":"product","text":"Commerce search ranking","span_ids":[spans[1]["id"]]},{"kind":"change","text":"Tested a machine learning reranking model for commerce search ranking.","span_ids":[spans[2]["id"]]}]}]}]})
        f,e=research_facts("Shopify Engineering",ENGINEERING_SEGMENTS[1],[r],date(2026,12,1),date(2026,12,1),{},ask)
        self.assertEqual(len(f),1,e)
        self.assertEqual(f[0]["intelligence_type"],"engineering")
        self.assertIn("Search & Retrieval",f[0]["technology_topics"])
        self.assertEqual(f[0]["maturity"],"unknown")
        self.assertEqual(f[0]["status"],"draft")
    def test_explicit_feed_failure_html_fallback_and_scope(self):
        v=next(v for v in json.loads((ROOT/"site/vendors.json").read_text()) if v["name"]=="Walmart Global Tech")
        seen=[]
        def fetch(collector,url,hosts):
            seen.append(url)
            if "/feed/" in url: raise ValueError("unavailable feed")
            return {"url":url,"text":"engineering blog","links":[{"url":"https://medium.com/other-publication/search-ranking","label":"Search ranking"}],"feeds":[],"evidence":[],"ingestion":"html"}
        def search(*args): return [{"url":"https://medium.com/other-publication/search-ranking","label":"Search ranking"}]
        def ask(*args): return '{"followups":[]}'
        f,h,e=run_vendor(v,date(2026,12,1),date(2026,12,7),None,{},{"alternatives":{},"max_pages_per_source":4},[],[],[],ask,fetch,search)
        self.assertEqual(len(seen),2)
        self.assertTrue(any("/feed/walmartglobaltech" in u for u in seen))
        self.assertTrue(any("tech.walmart.com" in u for u in seen))
        self.assertFalse(any("other-publication" in u for u in seen))
        self.assertTrue(e)
        self.assertTrue(any(x["status"]=="accessible" for x in h))
