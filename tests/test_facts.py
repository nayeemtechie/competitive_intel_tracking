import json
import unittest
from datetime import date
from intel.facts import research_facts,validate_claim
from intel.spans import evidence_spans

# Reduced source excerpts from run 47830767882; reviewer verdicts are mocked.
CASES=[
("Algolia","2025-03-21","March 21, 2025","NeuralSearch Presets","Introducing NeuralSearch Presets","These presets, available to NeuralSearch customers today, let you configure NeuralSearch with a single click.","Blend semantic and keyword search on every query, giving priority to exact keyword matches but with semantic matches mixed in."),
("Coveo","2026-03-23","March 23, 2026","Coveo Conversational Product Discovery","Coveo Conversational Product Discovery is available today as an add-on feature for Coveo for Commerce.","Coveo Conversational Product Discovery is available today as an add-on feature for Coveo for Commerce.","Built on Coveo's agentic orchestration architecture, the discovery agent coordinates multiple AI capabilities to interpret shopper intent, retrieve relevant products from a retailer's catalog, and assemble responses that remain grounded in catalog data and merchandising rules."),
("Bloomreach","2025-01-08","January 8, 2025","Multi-language semantic search support","We are excited to share two new enhancements in multi-language semantic search.","Additional language support: Bulgarian and Croatian catalogs can now benefit from semantic search capabilities.","Product type keyword precision helps improve keyword recall precision by matching products using the product type extracted from the query, synonyms, and user behavior data."),
("Constructor","2025-11-06","November 6, 2025","AI Product Insights Agent","That’s why we’re excited to unveil the newest addition to our Agentic Suite","AI Product Insights Agent (PIA) is an LLM-powered chat agent that delivers instant answers to final product questions directly on PDPs.","The PIA widget can be embedded anywhere within your PDP template"),
("Adobe Target","2026-04-07","April 7, 2026","iOS Target 5.1.0","Added timeout parameter to the prefetchContent API.","Added timeout parameter to the prefetchContent API.","")]
class FactTests(unittest.TestCase):
    def run_case(self,index,reject=(),mutate=None):
        company,d,quote,product,change,capability,arch=CASES[index]
        record={"evidence_id":"record"+str(index),"source_url":"https://example.com/"+str(index),"published_at":d,"date_quote":quote,"date_origin":"visible_date_heading","text":"\n".join(dict.fromkeys(x for x in (quote,product,change,capability,arch) if x))}
        spans=evidence_spans(record)
        def ask(system,prompt,config):
            data=json.loads(prompt)
            if "claims" in data:
                decisions=[{"claim_id":c["claim_id"],"accepted":c["kind"] not in reject,"reason":"unsupported" if c["kind"] in reject else "supported"} for c in data["claims"]]
                if mutate: decisions=mutate(decisions)
                return json.dumps({"decisions":decisions})
            claims=[]
            for kind,txt in (("product",product),("change",change),("capability",capability),("architecture",arch),("availability",capability if index in (0,1) else "")):
                if txt: claims.append({"kind":kind,"text":txt,"span_ids":[s["id"] for s in spans if txt in s["text"]]})
            claims.append({"kind":"potential_value","text":"Potentially improves conversion.","span_ids":[spans[-1]["id"]]})
            return json.dumps({"findings":[{"evidence_id":record["evidence_id"],"claims":claims}]})
        return research_facts(company,"Search & Discovery",[record],date.fromisoformat(d),date.fromisoformat(d),{},ask)
    def test_all_five_partial_acceptance(self):
        for i in range(5):
            with self.subTest(vendor=CASES[i][0]):
                f,log=self.run_case(i,reject=("potential_value",))
                self.assertEqual(len(f),1,log)
                self.assertNotIn("improves conversion",f[0]["owner_value"])
                self.assertEqual(f[0]["status"],"draft")
                self.assertTrue(f[0]["field_claim_ids"]["summary"])
                self.assertTrue(any(e["rejected_claims"] for e in log if e["stage"]=="fact_review"))
    def test_sparse_adobe(self):
        f,_=self.run_case(4,reject=("potential_value",))
        self.assertEqual(f[0]["documentation_depth"],"limited")
        self.assertEqual(f[0]["maturity"],"enhancement")
    def test_required_identity_and_change(self):
        for kind in ("product","change"):
            self.assertEqual(self.run_case(0,reject=(kind,))[0],[])
    def test_missing_duplicate_invented_review_ids(self):
        self.assertEqual(self.run_case(0,mutate=lambda ds:ds[1:])[0],[])
        self.assertEqual(self.run_case(0,mutate=lambda ds:ds+[ds[0]])[0],[])
        self.assertEqual(self.run_case(0,mutate=lambda ds:[{**ds[0],"claim_id":"invented"}]+ds[1:])[0],[])
    def test_rejected_availability_no_upgrade(self):
        f,_=self.run_case(1,reject=("availability","potential_value"))
        self.assertNotEqual(f[0]["maturity"],"ga")
    def test_source_bound_ids(self):
        r={"evidence_id":"r","source_url":"https://example.com/a","published_at":"2026-04-07","text":"Added timeout parameter."}
        spans={s["id"]:s for s in evidence_spans(r)}
        c={"kind":"change","text":"Added timeout parameter.","span_ids":list(spans)}
        self.assertEqual(validate_claim(c,r,spans),validate_claim(c,r,spans))
        foreign=evidence_spans({**r,"source_url":"https://example.com/b"})[0]["id"]
        self.assertIsNone(validate_claim({**c,"span_ids":[foreign]},r,spans))
        self.assertIsNone(validate_claim({**c,"kind":"potential_value"},r,spans))
    def test_trace(self):
        f,_=self.run_case(0,reject=("potential_value",))
        g,_=self.run_case(0,reject=("potential_value",))
        self.assertEqual(f,g)
        ids={c["claim_id"] for c in f[0]["verified_claims"]}
        self.assertTrue(all(cid in ids for refs in f[0]["field_claim_ids"].values() for cid in refs))
