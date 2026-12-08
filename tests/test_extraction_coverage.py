import json
import unittest
from datetime import date
from intel.facts import research_facts,claim_metrics
from intel.extraction_coverage import batch_records,validate_outcomes
from intel.engineering import ENGINEERING_SEGMENTS
from intel.spans import evidence_spans

# Verbatim reduced source excerpts from artifact 16199015198 (run 48127008109).
# Original metadata retained; span IDs are regenerated for reduced text.
def record(eid,slug,d,text,size):
    return {"evidence_id":eid,"source_url":"https://shopify.engineering/"+slug,"published_at":d,"date_quote":d+"T00:00:00.000Z","date_origin":"publication_metadata","text":text,"article_verified":True,"article_body_chars":size}
BFCM=record("52a64068a58a951350f28b4d","bfcm-war-room","2026-12-04","""Inside Shopify's BFCM war room
2026-12-04T00:00:00.000Z
Peak traffic at the edge reached 13.1 million requests per second. This year, for the first time, that traffic was served across two CDNs: Cloudflare and Google.
Shopify Search, our new search engine, had an average of 19.2K queries per second across billions of products.
Shopify Functions ran 252K times per second at peak—custom discounts and rules from merchants.""",2326)
CAT=record("dda18dc088cdeedd2c1f9ce3","option-standardization","2026-12-04","""Product option standardization: Making product choices clear to AI
2026-12-04T00:00:00.000Z
Shopify Catalog brings product data from across Shopify into a shared structure. Developers and AI shopping agents can access that data through the Catalog API.
Shopify’s Standard Product Taxonomy, which we open source, gives us a shared vocabulary of product categories, attributes, and values. An attribute is a property, like Color. One possible value is Black. Existing taxonomy is a good starting point, but it can’t anticipate every useful property or value in an ever-changing catalog.""",19362)
TREE=record("3bd37aaa513acb1a6b09ce21","treewalker","2026-12-02","""TreeWalker: Avoiding redundant work across rows and trees
2026-12-02T00:00:00.000Z
Shopify uses machine learning models to predict delivery dates, with estimates showing up in many places: in agentic search results, on product pages, at checkout, and in the Shop app.
We built TreeWalker to make those repeated delivery predictions faster. Our Rust inference engine for tree ensembles shares decisions on fixed features and reuses repeated tests across trees. In internal model-scoring measurements, TreeWalker scored our delivery model 3.96× faster than our current delivery evaluator with the same training, trees, and results.""",13816)
WEB=record("af843c482d6ef3ee0715568e","webmcp","2026-12-01","""Shipping WebMCP tools in storefronts and Checkout
2026-12-01T00:00:00.000Z
In August, Shopify shipped WebMCP tools to every Liquid storefront, with the latest Hydrogen storefronts following. In September, we quickly followed that with Checkout WebMCP, so agents can take a buyer through checkout in co-browsing mode, with the buyer confirming the order.
WebMCP fixes that. The page registers tools, each with a description and input/output schemas, and the agent calls them directly.""",14995)
def span(r,anchor):
    return next(s["id"] for s in evidence_spans(r) if anchor in s["text"])
def claim(r,k,text,anchor): return {"kind":k,"text":text,"span_ids":[span(r,anchor)]}
def outcome(r,product,change,anchor):
    return {"evidence_id":r["evidence_id"],"status":"findings_extracted","reason_code":"none","reason":"","span_ids":[],"findings":[{"evidence_id":r["evidence_id"],"claims":[claim(r,"product",product,product),claim(r,"change",change,anchor)]}]}
C=outcome(CAT,"Shopify Catalog","Shopify Catalog brings product data from across Shopify into a shared structure.","Shopify Catalog brings")
T=outcome(TREE,"TreeWalker","Built a Rust inference engine for tree ensembles that reuses repeated tests across trees.","We built TreeWalker")
W=outcome(WEB,"WebMCP","Shopify shipped WebMCP tools to every Liquid storefront.","In August")
B=outcome(BFCM,"Shopify Search","Shopify Search is a new search engine.","Shopify Search, our new")
EX={"evidence_id":BFCM["evidence_id"],"status":"no_qualifying_development","reason_code":"operational_metrics_only","reason":"The article reports query throughput, not a technical change.","span_ids":[span(BFCM,"Shopify Search, our new")],"findings":[]}
def run(records,answers,exclusion=False,config=None,reject_change=False):
    calls=[]
    def ask(system,prompt,cfg):
        payload=json.loads(prompt);kind=cfg["usage_kind"];calls.append((kind,payload))
        if kind=="fact_review":
            return json.dumps({"decisions":[{"claim_id":c["claim_id"],"accepted":not(reject_change and c["kind"]=="change"),"reason":"unsupported" if reject_change and c["kind"]=="change" else "supported"} for c in payload["claims"]]})
        if kind=="exclusion_review":
            return json.dumps({"accepted":exclusion,"reason_code":"supported" if exclusion else "contradicted"})
        return json.dumps({"results":answers.pop(0)})
    f,e=research_facts("Shopify Engineering",ENGINEERING_SEGMENTS[1],records,date(2026,12,1),date(2026,12,7),{"engineering_batch_max_records":3,"engineering_batch_estimated_input_tokens":32000,**(config or {})},ask)
    return f,e,calls
class CoverageTests(unittest.TestCase):
    def test_omission_recovery_only_missing_records(self):
        f,e,calls=run([CAT,TREE,WEB],[[C],[T,W]])
        repair=next(p for k,p in calls if k=="fact_extraction_repair")
        self.assertEqual({r["evidence_id"] for r in repair["evidence"]},{TREE["evidence_id"],WEB["evidence_id"]})
        self.assertEqual(len(f),3,e)
        m=claim_metrics(e)
        self.assertEqual((m["expected_records"],m["resolved_records"],m["recovered_records"]),(3,3,2))
        self.assertTrue(all(x["accepted_claim_details"] for x in e if x["stage"]=="fact_review"))
    def test_duplicate_and_unknown_id(self):
        maps={r["evidence_id"]:{s["id"]:s for s in evidence_spans(r)} for r in [CAT,TREE,WEB]}
        valid,errors,issues=validate_outcomes({"results":[C,C,T,{**W,"evidence_id":"foreign"}]},maps)
        self.assertEqual(set(valid),{TREE["evidence_id"]})
        self.assertEqual(errors[CAT["evidence_id"]],["duplicate_outcome_evidence_id"])
        self.assertEqual(errors[WEB["evidence_id"]],["missing_outcome_evidence_id"])
        self.assertIn("unknown_outcome_evidence_id",issues)
    def test_bfcm_exclusion_review_can_reject(self):
        f,e,calls=run([BFCM],[[EX],[B]],exclusion=False)
        self.assertEqual(len(f),1,e)
        payload=next(p for k,p in calls if k=="exclusion_review")
        self.assertTrue(any("two CDNs" in s["text"] for s in payload["article_spans"]))
        self.assertEqual(claim_metrics(e)["recovered_records"],1)
    def test_verified_exclusion_and_unresolved_insufficient(self):
        # Use simulated reviewer verdict, not a factual endorsement of BFCM exclusion.
        f,e,_=run([BFCM],[[EX]],exclusion=True)
        self.assertFalse(f);self.assertEqual(claim_metrics(e)["verified_exclusion_records"],1)
        insufficient={**EX,"reason_code":"insufficient_evidence"}
        f,e,_=run([BFCM],[[insufficient],[insufficient]],exclusion=True)
        self.assertEqual(claim_metrics(e)["unresolved_records"],1)
    def test_invalid_exclusion_spans_and_bounded_retry(self):
        bad={**EX,"span_ids":[span(WEB,"In August")]}
        f,e,calls=run([BFCM],[[bad],[]])
        self.assertFalse(f)
        self.assertEqual(claim_metrics(e)["unresolved_records"],1)
        self.assertEqual(sum(k=="fact_extraction_repair" for k,_ in calls),1)
        self.assertFalse(any(k=="exclusion_review" for k,_ in calls))
    def test_review_rejection_not_counted_as_resolved(self):
        f,e,_=run([TREE],[[T]],reject_change=True)
        self.assertFalse(f);self.assertEqual(claim_metrics(e)["unresolved_records"],1)
        review=next(x for x in e if x["stage"]=="fact_review")
        self.assertEqual(review["accepted_claim_details"][0]["text"],"TreeWalker")
    def test_batching_bounded_and_no_truncation(self):
        long={**CAT,"text":CAT["text"]*30}
        batches=list(batch_records([BFCM,long,TREE,WEB],True,{"engineering_batch_max_records":2,"engineering_batch_estimated_input_tokens":1000}))
        self.assertEqual([r for b in batches for r in b],[BFCM,long,TREE,WEB])
        self.assertTrue(all(len(b)<=2 for b in batches))
        self.assertTrue(any(b==[long] for b in batches))
    def test_foreign_group_and_empty_findings(self):
        maps={CAT["evidence_id"]:{s["id"]:s for s in evidence_spans(CAT)}}
        for bad in ({**C,"findings":[]},{**C,"findings":T["findings"]}):
            valid,errors,_=validate_outcomes({"results":[bad]},maps)
            self.assertFalse(valid);self.assertIn(CAT["evidence_id"],errors)
