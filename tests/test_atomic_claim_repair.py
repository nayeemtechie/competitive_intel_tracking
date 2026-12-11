import json
import unittest
from datetime import date
from intel.facts import research_facts,check_claim,claim_metrics
from intel.claim_repair import extractive_enum_split,merge_partial
from intel.consolidation import overlapping_developments
from intel.spans import evidence_spans

# Exact source records and rejected claims from historical-benchmark.zip,
# GitHub run 48712558027. Reviewer verdicts and successful repairs simulated.
ALG={"evidence_id":"b8ae5a926b3c89c56103ad28","source_url":"https://www.algolia.com/blog/product/introducing-neuralsearch-presets","published_at":"2025-03-21","date_quote":"March 21, 2025","date_origin":"visible_date_heading","text":"""Published:
March 21, 2025
Back to all blogs
Introducing NeuralSearch Presets
Estimated time to read: 5 minutes
Your customers expect search that just works. Accurately finding what they're looking for even when they use imperfect queries or don't know the exact terminology. Meanwhile, your business needs search that drives conversions and revenue, and keyword-driven search alone hasn’t met the mark.
Each business has unique search needs based on their catalog, customer behavior, and business goals. Traditionally, finding the right balance between keyword precision and semantic understanding required complex configuration and continuous adjustment by technical teams. Algolia's NeuralSearch Presets eliminate this complexity by giving you ready-to-use configurations tailored for common business scenarios.
Introducing NeuralSearch Presets
These presets, available to NeuralSearch customers today, let you configure NeuralSearch with a single click. You get to choose how much of a difference you want NeuralSearch to make in the rankings. Here are your choices:
What it does
When to use it
Default
Blend semantic and keyword search on every query, giving priority to exact keyword matches but with semantic matches mixed in.
When you don’t have a particular need for a different preset.
Conservative
Only run semantic search on queries that wouldn’t get any results for keyword searches.
When your search is already working as you want it and you want minimal initial impact.
Expanded Reach
Only run semantic search on queries that get just a few results for keyword searches.
When your search right now could use some work.
Append Only
Run semantic search on every query, but only display the results after the keyword results.
When you just want more results, especially if your records don’t contain enough keywords to show up in keyword query result sets.
Optimal Mode
Dynamically determine how much blending between semantic and keyword search is appropriate for each query."""}
BLOOM={"evidence_id":"77c5297ed6d5538e4f990269","source_url":"https://documentation.bloomreach.com/discovery/changelog/release-2025-01","published_at":"2025-01-08","date_quote":"January 8, 2025","date_origin":"visible_date_heading","text":"""Back to All
Release date: January 8, 2025
TL;DR: New enhancements in multi-language semantic search. Fixed a minor bug to avoid errors.
⚡Improvements
Multi-language semantic search support
We are excited to share two new enhancements in multi-language semantic search.
What’s new?
More precise recall: Semantic Search now supports Product type keyword precision in all non-English languages. Product type keyword precision helps improve keyword recall precision by matching products using the product type extracted from the query, synonyms, and user behavior data.
Additional language support: Bulgarian and Croatian catalogs can now benefit from semantic search capabilities.
How is this useful?
Non-English catalogs can now leverage Bloomreach’s semantic engine to optimize search recall, enhancing the overall product discovery experience.
Feature access
By default, all new and existing customers will have access. Visit the documentation article to learn more.
🐛Bug fix
We have enhanced our frontend system to better handle ‘*’ queries for different merchandising operations. This improvement will help avoid 4xx errors. For a list of merchandising operations supported with the ‘*’ query, please refer to the detailed table.
👍
Subscribe to Search Release Email Notifications
Subscribe to Search Release email notifications by filling out this form."""}
AS={s["id"]:s for s in evidence_spans(ALG)}
BS={s["id"]:s for s in evidence_spans(BLOOM)}
def raw(kind,text,nums,prefix="s0ae103cc1af4d8ff"):
    return {"kind":kind,"text":text,"span_ids":[f"{prefix}_{i:02d}" for i in nums]}
P=raw("product","NeuralSearch Presets",[4])
A=raw("availability","NeuralSearch Presets are available to NeuralSearch customers today",[7,9])
C=raw("capability","NeuralSearch Presets let you configure NeuralSearch with a single click to balance keyword precision and semantic understanding.",[7,9])
X=raw("change","Introduced five NeuralSearch Presets: Default, Conservative, Expanded Reach, Append Only, Optimal Mode for different blending of semantic and keyword search.",[12,13,15,16,18,19,21,22,24])
V=raw("potential_value","Potentially reduces complexity and ongoing configuration efforts by technical teams for blending keyword and semantic search.",[7])
OLD=[P,A,C,V]
def group(r,claims): return {"evidence_id":r["evidence_id"],"claims":claims}
def run(record,outputs,reject=(),config=None):
    calls=[]
    def ask(system,prompt,cfg):
        payload=json.loads(prompt);calls.append((cfg["usage_kind"],system,payload))
        if cfg["usage_kind"].startswith("fact_review"):
            return json.dumps({"decisions":[{"claim_id":c["claim_id"],"accepted":c["kind"] not in reject,"reason":"unsupported" if c["kind"] in reject else "supported"} for c in payload["claims"]]})
        return json.dumps({"findings":outputs.pop(0)})
    d=date.fromisoformat(record["published_at"])
    f,e=research_facts("Vendor","Search & Discovery",[record],d,d,config or {},ask)
    return f,e,calls
def b(kind,text,nums):
    return raw(kind,text,nums,"s9d3dbce6f25da6f4")
BP=b("product","multi-language semantic search",[5])
BC1=b("change","Semantic Search now supports Product type keyword precision in all non-English languages.",[8])
BC2=b("change","Bulgarian and Croatian catalogs can now benefit from semantic search capabilities.",[9])
BC3=b("change","Semantic Search now supports Product type keyword precision in all non-English languages, improving keyword recall precision by matching products using product type from query, synonyms, and user behavior.",[8])
BC4=b("change","Bulgarian and Croatian catalogs now have semantic search capabilities support.",[9])
BUG=b("change","Frontend system improved to better handle '*' queries for merchandising operations, avoiding 4xx errors.",[15])
BA=b("availability","By default, all new and existing customers will have access.",[13])
BV=b("potential_value","Potentially improves keyword recall precision and overall product discovery for non-English catalogs.",[8,11])
BA2=b("availability","By default, all new and existing customers will have access to multi-language semantic search enhancements.",[13])
BV2=b("potential_value","Potentially enhances search recall and product discovery experience in non-English catalogs and reduces frontend errors for merchandising queries.",[8,9,15])
def finding(claims):
    return {"company":"Bloomreach","segment":"Search & Discovery","title":BP["text"],"evidence_id":BLOOM["evidence_id"],"source_url":BLOOM["source_url"],"published_at":BLOOM["published_at"],"verified_claims":[check_claim(c,BLOOM,BS)[0] for c in claims]}
class AtomicClaimRepairTests(unittest.TestCase):
    def test_actual_algolia_failure_and_omitted_change_recovery(self):
        self.assertEqual(check_claim(X,ALG,AS)[1],"claim_span_count_invalid")
        f,e,calls=run(ALG,[[group(ALG,[P,A,C,X,V])],[group(ALG,OLD)]])
        self.assertEqual(len(f),1,e)
        self.assertEqual([k for k,_,_ in calls],["fact_extraction","fact_extraction_repair","fact_review"])
        repair=next((s,p) for k,s,p in calls if k=="fact_extraction_repair")
        self.assertIn("required_kinds",repair[0])
        target=repair[1]["repair_groups"][0]
        self.assertEqual(target["required_kinds"],["change"])
        self.assertEqual(target["rejected_claims"][0]["claim"],X)
        self.assertEqual(target["rejected_claims"][0]["original_span_count"],9)
        self.assertEqual(target["valid_claims"],OLD)
        self.assertTrue(any(x["stage"]=="fact_extraction" and x["attempt"]==2 and "group_missing_change" in x["issues"] for x in e))
        claims=f[0]["verified_claims"]
        self.assertEqual(len(claims),10)
        self.assertTrue(all(1<=len(c["span_ids"])<=8 for c in claims))
        self.assertTrue(all(check_claim(c,ALG,AS)[0]["claim_id"] in {x["claim_id"] for x in claims} for c in OLD))
        self.assertTrue(any(c["kind"]=="change" and c["text"]=="Introducing NeuralSearch Presets" for c in claims))
        self.assertTrue(any(c["text"].startswith("Optimal Mode:") and c["span_ids"]==raw("capability","",[24,25])["span_ids"] for c in claims))
        self.assertEqual(claim_metrics(e)["extractive_repair_candidates"],6)
    def test_split_must_survive_independent_review(self):
        f,e,_=run(ALG,[[group(ALG,[P,A,C,X,V])],[group(ALG,OLD)]],reject=("change",))
        self.assertFalse(f)
        self.assertEqual(claim_metrics(e)["extractive_repair_groups"],1)
        self.assertEqual(claim_metrics(e)["semantic_rejected_decisions"],1)
    def test_no_split_foreign_or_unmatched_label(self):
        valid=[check_claim(c,ALG,AS)[0] for c in OLD]
        for bad in ({**X,"span_ids":X["span_ids"][:-1]+["foreign"]},{**X,"text":X["text"].replace("Optimal Mode","Invented Mode")},{**X,"text":X["text"].replace("five","six")},{**X,"span_ids":X["span_ids"][:8]}):
            self.assertEqual(extractive_enum_split(bad,valid,AS),[])
    def test_model_split_repair_retains_first_pass_claims(self):
        # Model returns a smaller explicit change referencing one rejected
        # preset's exact source spans, but omits first-pass optional claims.
        smaller=raw("change","Introduced the Default NeuralSearch preset for blended semantic and keyword search.",[8,12,13])
        cap=raw("capability","Default blends semantic and keyword search on every query.",[12,13])
        f,e,_=run(ALG,[[group(ALG,[P,A,C,X,V])],[group(ALG,[P,smaller,cap])]])
        self.assertEqual(len(f),1,e)
        self.assertTrue(all(check_claim(c,ALG,AS)[0]["claim_id"] in {x["claim_id"] for x in f[0]["verified_claims"]} for c in OLD))
        self.assertFalse(any(x["stage"]=="extractive_claim_repair" for x in e))
    def test_actual_bloomreach_mixed_group_is_not_duplicate(self):
        original=finding([BP,BC1,BC2,BA,BV])
        mixed=finding([BP,BC3,BC4,BA2,BUG,BV2])
        self.assertTrue(all(original["verified_claims"]))
        self.assertTrue(all(mixed["verified_claims"]))
        self.assertFalse(overlapping_developments(original,mixed))
        # Without the distinct frontend change, the two paraphrased anchors
        # are equivalent enough to consolidate; unrelated bug remains separate.
        pure=finding([BP,BC3,BC4,BA2])
        self.assertTrue(overlapping_developments(original,pure))
        self.assertFalse(overlapping_developments(original,{**pure,"evidence_id":"foreign"}))
    def test_shared_change_with_extra_anchor_not_merged_before_review(self):
        # Both groups share an EXACT change ID; second has distinct extra
        # anchor. Do not let pre-review exact dedup bypass the final guard.
        f,e,_=run(BLOOM,[[group(BLOOM,[BP,BC1]),group(BLOOM,[BP,BC1,BUG])]])
        self.assertEqual(len(f),2,e)
        self.assertEqual(claim_metrics(e)["reviewed_claims"],5)
        self.assertEqual(claim_metrics(e)["unique_developments"],2)
    def test_ambiguous_partial_not_merged(self):
        valid=[check_claim(c,ALG,AS)[0] for c in OLD]
        small=raw("change","Introduced Default preset.",[12,13])
        fixed=[check_claim(c,ALG,AS)[0] for c in [P,small]]
        bad=[{"reason":"claim_span_count_invalid","claim":X}]
        self.assertIsNone(merge_partial(ALG["evidence_id"],fixed,[(ALG["evidence_id"],valid,bad),(ALG["evidence_id"],valid,bad)]))
