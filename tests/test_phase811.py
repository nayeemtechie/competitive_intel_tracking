import json
import unittest
from datetime import date
from intel.discovery import window_rank,discovery_prompt
from intel.hybrid import run_vendor
from intel.articles import article_records
from intel.facts import check_claim
from intel.spans import evidence_spans

# Captured candidate URLs and failure classes from runs 49219813261,
# 49221685846, 49221748212. DOM fixtures are synthetic, not captured HTML.
class Phase811Tests(unittest.TestCase):
    def test_bloomreach_historical_priority(self):
        host="documentation.bloomreach.com"
        base="https://"+host+"/discovery/changelog/release-"
        urls=[base+x for x in ("2026-53","2026-52","2026-51","2025-12","2024-72","2025-81")]
        ranked=window_rank([{"url":x} for x in urls],{host},date(2025,1,2),date(2025,1,8))
        self.assertTrue(all("2025" in x["url"] for x in ranked[:2]))
    def test_constructor_targeted_vs_blind(self):
        s,e=date(2025,10,31),date(2025,11,6)
        targeted=discovery_prompt("Constructor",s,e,{"constructor.com"},"AI Product Insights Agent")
        blind=discovery_prompt("Constructor",s,e,{"constructor.com"})
        self.assertIn('"AI Product Insights Agent"',targeted)
        self.assertNotIn("AI Product Insights Agent",blind)
        self.assertNotIn("introducing-ai-product-insights-agent",targeted)
        self.assertIn("after:2025-10-30",targeted)
    def test_constructor_fallback_not_starved_by_registry_cache(self):
        host="constructor.com";base="https://"+host
        initial=base+"/blog/enhancing-product-discovery-through-ai-agents"
        fallback=base+"/solutions/product-insights-agent"
        sources=[{"segment":"Search & Discovery","url":base+"/registry/"+str(i)} for i in range(16)]
        vendor={"name":"Constructor","segments":["Search & Discovery"],"sources":sources}
        seen=[];calls=[];trace=[]
        def fetch(c,u,h):
            seen.append(u)
            return {"url":u,"text":"No qualifying records","links":[],"feeds":[],"evidence":[]}
        def search(v,s,e,h,cfg,usage):
            calls.append(cfg.get("fallback_search",False))
            return [{"url":fallback if calls[-1] else initial,"label":"Search result"}]
        def ask(*a): self.fail("No planning or extraction expected")
        run_vendor(vendor,date(2025,10,31),date(2025,11,6),None,{},{"alternatives":{},"max_planning_calls_per_vendor":0,"max_search_calls_per_vendor":2},[],trace,[],ask,fetch,search)
        self.assertIn(fallback,seen)
        self.assertEqual(calls,[False,True])
        self.assertEqual(trace[-1]["search_calls"],2)
        self.assertEqual(trace[-1]["planning_calls"],0)
    def test_target_div_prose_requires_publication(self):
        u="https://tech.target.com/blog/advancing-NRF-retail-fraud-taxonomy"
        prose="This technical implementation describes how a retail platform evaluates transaction signals and improves classification using independently measured evaluation data. "
        html='<html><head><link rel="canonical" href="'+u+'"><meta property="og:type" content="article"><meta property="article:published_time" content="2026-12-10"></head><body><main><h1>Retail fraud taxonomy</h1></main><article>'+("<div>"+prose+"</div>")*4+'</article></body></html>'
        records,diag=article_records(u,html)
        self.assertEqual(len(records),1,diag)
        self.assertFalse(article_records(u,html.replace('content="2026-12-10"','content=""'))[0])
    def test_uber_main_requires_canonical_and_publication(self):
        u="https://www.uber.com/us/en/blog/introducing-shard-manager/"
        prose="The engineering team implemented a distributed model serving architecture to manage search workloads and reduce repeated computation across independently deployed services. "
        html='<html><head><link rel="canonical" href="'+u+'"><meta property="article:published_time" content="2026-12-10"></head><body><main><h1>Introducing shard manager</h1>'+("<p>"+prose+"</p>")*4+'</main></body></html>'
        records,diag=article_records(u,html)
        self.assertEqual(len(records),1,diag)
        self.assertFalse(article_records(u,html.replace('content="2026-12-10"','content=""'))[0])
    def test_walmart_canonical_conflict_remains_blocked(self):
        u="https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/designing-governable-agents.html"
        html='<link rel="canonical" href="https://tech.walmart.com/unrelated">'
        records,diag=article_records(u,html)
        self.assertFalse(records)
        self.assertEqual(diag["canonical_conflict_count"],1)
    def test_announcekit_unapproved(self):
        from intel.hybrid import trusted
        self.assertFalse(trusted("https://announcekit.co/constructor",{"releases.constructor.io"}))
    def test_airbnb_exact_literal_wrong_reference(self):
        r={"evidence_id":"b17d817c1b94e071d3ced2f9","source_url":"https://airbnb.tech/ai-ml/understood-unaligned-or-unrouted/","published_at":"2026-12-08","text":"The fix we propose is cheap and needs only API access: alongside every refusal measure, check whether the model understood the prompt and whether it judged it harmful, and report results by how a language is written, not only by language.\nHere are the three questions as prompts you can send; we call this the Understand–Recognize–Refuse (URR) check, and it is item 2 of the standard above."}
        spans={s["id"]:s for s in evidence_spans(r)}
        ids=list(spans)
        c={"kind":"product","text":"Understand–Recognize–Refuse (URR) check","span_ids":[ids[0]]}
        self.assertEqual(check_claim(c,r,spans)[1],"claim_product_not_in_cited_span")
        matches=[sid for sid in spans if check_claim({**c,"span_ids":[sid]},r,spans)[0]]
        self.assertEqual(matches,[ids[1]])
