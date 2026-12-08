import json
import unittest
from datetime import date
from intel.facts import research_facts,check_claim,claim_metrics,group_check
from intel.spans import evidence_spans

# Exact reduced lines from artifact 16159244090, run 48044546252.
ALG={"evidence_id":"b8ae5a926b3c89c56103ad28","source_url":"https://www.algolia.com/blog/product/introducing-neuralsearch-presets","published_at":"2025-03-21","date_quote":"March 21, 2025","date_origin":"visible_date_heading","text":"March 21, 2025\nIntroducing NeuralSearch Presets\nThese presets, available to NeuralSearch customers today, let you configure NeuralSearch with a single click. You get to choose how much of a difference you want NeuralSearch to make in the rankings. Here are your choices:\nDefault\nBlend semantic and keyword search on every query, giving priority to exact keyword matches but with semantic matches mixed in.\nConservative\nOnly run semantic search on queries that wouldn’t get any results for keyword searches."}
BLOOM={"evidence_id":"77c5297ed6d5538e4f990269","source_url":"https://documentation.bloomreach.com/discovery/changelog/release-2025-01","published_at":"2025-01-08","date_quote":"January 8, 2025","date_origin":"visible_date_heading","text":"Release date: January 8, 2025\nMulti-language semantic search support\nWe are excited to share two new enhancements in multi-language semantic search.\nMore precise recall: Semantic Search now supports Product type keyword precision in all non-English languages. Product type keyword precision helps improve keyword recall precision by matching products using the product type extracted from the query, synonyms, and user behavior data.\nAdditional language support: Bulgarian and Croatian catalogs can now benefit from semantic search capabilities.\nBug fix\nWe have enhanced our frontend system to better handle ‘*’ queries for different merchandising operations. This improvement will help avoid 4xx errors. For a list of merchandising operations supported with the ‘*’ query, please refer to the detailed table."}
def claim(r,kind,text,anchor):
    return {"kind":kind,"text":text,"span_ids":[next(s["id"] for s in evidence_spans(r) if anchor in s["text"])]}
def group(r,*claims): return {"evidence_id":r["evidence_id"],"claims":list(claims)}
def run(r,outputs,reject=(),config=None):
    calls=[]
    def ask(system,prompt,cfg):
        calls.append(cfg["usage_kind"])
        data=json.loads(prompt)
        if "claims" in data:
            return json.dumps({"decisions":[{"claim_id":c["claim_id"],"accepted":c["kind"] not in reject,"reason":"unsupported" if c["kind"] in reject else "supported"} for c in data["claims"]]})
        return json.dumps({"findings":outputs.pop(0)})
    d=date.fromisoformat(r["published_at"])
    f,e=research_facts("Vendor","Search & Discovery",[r],d,d,config or {},ask)
    return f,e,calls
class ExtractionRepairTests(unittest.TestCase):
    def test_algolia_literal_identity_repair_retains_valid_claim(self):
        p=claim(ALG,"product","NeuralSearch Presets","Introducing NeuralSearch")
        bad={**p,"text":"Algolia NeuralSearch Presets"}
        change=claim(ALG,"change","Configure NeuralSearch with a single click.","These presets")
        arch=claim(ALG,"architecture","Blend semantic and keyword search on every query.","Blend semantic")
        f,e,c=run(ALG,[[group(ALG,bad,change,arch)],[group(ALG,p,change)]])
        self.assertEqual(len(f),1,e)
        self.assertEqual(f[0]["title"],p["text"])
        self.assertIn(arch["text"],f[0]["architecture"])
        self.assertIn("claim_product_not_in_cited_span",e[0]["issues"])
        self.assertEqual(c,["fact_extraction","fact_extraction_repair","fact_review"])
        m=claim_metrics(e)
        self.assertEqual(m["invalid_claims"],1);self.assertEqual(m["reviewed_claims"],3)
        self.assertEqual(m["accepted_claims"],3)
    def test_bloomreach_two_groups_and_invalid_group_repair(self):
        p=claim(BLOOM,"product","Multi-language semantic search support","Multi-language semantic search support")
        c=claim(BLOOM,"change","Bulgarian and Croatian catalogs can now benefit from semantic search capabilities.","Additional language support")
        bug=claim(BLOOM,"product","frontend system","frontend system")
        fix=claim(BLOOM,"change","Enhanced handling of ‘*’ queries for merchandising operations.","frontend system")
        f,e,calls=run(BLOOM,[[group(BLOOM,p,c),group(BLOOM,bug)],[group(BLOOM,bug,fix)]])
        self.assertEqual(len(f),2,e)
        self.assertIn("group_claim_count_invalid",e[0]["issues"])
        self.assertEqual(claim_metrics(e)["synthesized_findings"],2)
        self.assertEqual(calls.count("fact_extraction_repair"),1)
    def test_bounded_repair_and_private_redaction(self):
        c=claim(ALG,"change","Configure NeuralSearch with a single click.","These presets")
        p=claim(ALG,"product","SECRET bogus identity","Introducing NeuralSearch")
        f,e,calls=run(ALG,[[group(ALG,p,c)],[group(ALG,p,c)]],config={"key":"SECRET"})
        self.assertFalse(f);self.assertEqual(len(calls),2)
        self.assertNotIn("SECRET",json.dumps(e))
        self.assertIn("[REDACTED]",json.dumps(e))
    def test_unknown_span_and_duplicate_and_unqualified(self):
        spans={s["id"]:s for s in evidence_spans(ALG)}
        c=claim(ALG,"change","Configure NeuralSearch with a single click.","These presets")
        for raw,reason in [({**c,"span_ids":["foreign"]},"claim_span_id_unknown_or_foreign"),({**c,"span_ids":c["span_ids"]*2},"claim_span_ids_duplicate"),({**c,"kind":"potential_value"},"claim_value_unqualified"),({**c,"text":"x"*301},"claim_text_too_long")]:
            self.assertEqual(check_claim(raw,ALG,spans)[1],reason)
    def test_announcement_from_verified_availability(self):
        p=claim(ALG,"product","NeuralSearch Presets","Introducing NeuralSearch")
        c=claim(ALG,"change","Configure NeuralSearch with a single click.","These presets")
        a=claim(ALG,"availability","Introducing NeuralSearch Presets","Introducing NeuralSearch")
        f,_,_=run(ALG,[[group(ALG,p,c,a)]])
        self.assertEqual(f[0]["maturity"],"announced")
        f,_,_=run(ALG,[[group(ALG,p,c,a)]],reject=("availability",))
        self.assertEqual(f[0]["maturity"],"unknown")
    def test_review_still_required_after_repair(self):
        p=claim(ALG,"product","NeuralSearch Presets","Introducing NeuralSearch")
        c=claim(ALG,"change","Configure NeuralSearch with a single click.","These presets")
        f,e,calls=run(ALG,[[group(ALG,{**p,"text":"Invented"},c)],[group(ALG,p,c)]],reject=("change",))
        self.assertFalse(f)
        self.assertEqual(claim_metrics(e)["rejected_claim_count"],1)
