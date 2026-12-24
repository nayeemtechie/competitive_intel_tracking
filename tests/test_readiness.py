import copy
import json
import unittest
from pathlib import Path
from intel.readiness import assess, consecutive_ready, traceable, summary

ROOT=Path(__file__).resolve().parents[1]
VENDORS=json.loads((ROOT/"site/vendors.json").read_text())
POLICY=json.loads((ROOT/"config/production_acceptance.json").read_text())
PROV={"run_id":"1","event":"schedule","workflow_result":"success","digest_sha256":"example-hash"}

def fixture():
    proof={"axes":dict.fromkeys(("novelty","relevance","attribution"),"supported"),"anchors":[{"axis":a,"claim_id":"c","span_id":"s","quote":"Changed product."} for a in ("novelty","relevance","attribution")]}
    f={"development_id":"d","evidence_id":"e","source_url":"https://example.com/release","status":"draft",
       "verified_claims":[{"claim_id":"c","kind":"change","span_ids":["s"]},{"claim_id":"p","kind":"product","span_ids":["s"]}],
       "verified_evidence_spans":[{"id":"s","text":"Changed product."}],
       "qualification":{"status":"qualified",**proof,"challenge":copy.deepcopy(proof)}}
    findings=[{**copy.deepcopy(f),"development_id":str(i)} for i in range(5)]
    return {"pipeline_stage":"full","week_start":"2026-12-21","week_end":"2026-12-27","status":"draft","execution_status":"partial",
            "companies_attempted":[v["name"] for v in VENDORS],"coverage":[{"company":v["name"],"status":"accessible"} for v in VENDORS],
            "qualification_metrics":{"unresolved":0},"extraction_coverage":[{"unresolved_records":0}],"findings":findings,
            "provider_usage":{"status":"within_budget","estimated_cost_usd":1.2,"total_tokens":2000,"blocked_calls":[],
                              "calls_by_vendor":{VENDORS[0]["name"]:1},"limits":{"max_estimated_cost_usd":20,"max_total_tokens":4000000,"max_api_calls_per_vendor":100}}}

def annotations():
    return {"reviewer":"independent human","independently_reviewed":True,"digest_sha256":"example-hash",
            "labels":{str(i):"positive" for i in range(5)},
            "references":[{"reference_id":str(i),"source_url":"https://example.com/"+str(i),"matched_development_id":str(i)} for i in range(5)]}

class ReadinessTests(unittest.TestCase):
    def test_missing_artifact_and_missing_labels_not_ready(self):
        self.assertEqual(assess(None,VENDORS,POLICY)["status"],"not_ready")
        r=assess(fixture(),VENDORS,POLICY,provenance=PROV)
        self.assertEqual(r["status"],"pending_review")
        self.assertEqual(r["checks"]["known_development_recall"]["status"],"unverified")
        self.assertIn("unverified",summary(r))
    def test_full_gate_and_two_distinct_contiguous_runs(self):
        a=assess(fixture(),VENDORS,POLICY,annotations(),PROV)
        self.assertEqual(a["status"],"ready")
        d=fixture();d.update(week_start="2026-12-28",week_end="2027-01-03")
        rev=annotations();rev["digest_sha256"]="second-hash"
        b=assess(d,VENDORS,POLICY,rev,{**PROV,"run_id":"2","digest_sha256":"second-hash"})
        self.assertTrue(consecutive_ready(a,b))
        self.assertFalse(consecutive_ready(a,a))
        b["week_end"]="2027-01-10"
        self.assertFalse(consecutive_ready(a,b))
    def test_provider_exhausted_and_missing_vendor_fail(self):
        d=fixture();d["provider_usage"]["blocked_calls"]=[{"reason":"token_budget"}]
        d["coverage"].pop()
        r=assess(d,VENDORS,POLICY,annotations(),PROV)
        self.assertEqual(r["status"],"not_ready")
        self.assertEqual(r["checks"]["provider_budget"]["status"],"fail")
        self.assertEqual(r["checks"]["per_organization_access"]["status"],"fail")
    def test_organization_scope_follows_the_registry(self):
        def scope(attempted,vendors):
            d=fixture();d["companies_attempted"]=attempted
            return assess(d,vendors,POLICY)["checks"]["organization_scope"]["status"]
        names=[v["name"] for v in VENDORS]
        grown=VENDORS+[{**VENDORS[0],"name":"New vendor"}]
        self.assertEqual(scope(names+["New vendor"],grown),"pass")
        self.assertEqual(scope(names,grown),"fail")
        self.assertEqual(scope(names+names[:1],VENDORS),"fail")
        self.assertEqual(scope([],[]),"fail")
    def test_diagnostic_run_cannot_pass(self):
        d=fixture();d["pipeline_stage"]="reviewed-extraction"
        r=assess(d,VENDORS,POLICY,annotations(),{**PROV,"event":"workflow_dispatch"})
        self.assertEqual(r["checks"]["scheduled_full_week"]["status"],"fail")
    def test_traceability_missing_challenge_and_cross_reference(self):
        f=fixture()["findings"][0]
        self.assertTrue(traceable(f))
        f["qualification"]["challenge"]["anchors"][0]["span_id"]="foreign"
        self.assertFalse(traceable(f))
        del f["qualification"]["challenge"]
        self.assertFalse(traceable(f))
    def test_bad_or_insufficient_independent_labels_do_not_pass(self):
        r=annotations();r["digest_sha256"]="wrong"
        self.assertEqual(assess(fixture(),VENDORS,POLICY,r,PROV)["checks"]["independent_precision"]["status"],"unverified")
        r=annotations();r["labels"]["0"]="negative";r["references"][0]["matched_development_id"]=None
        a=assess(fixture(),VENDORS,POLICY,r,PROV)
        self.assertEqual(a["checks"]["independent_precision"]["status"],"fail")
        self.assertEqual(a["checks"]["known_development_recall"]["status"],"fail")
    def test_historical_baseline_is_not_a_production_pass(self):
        baseline=json.loads((ROOT/"config/incremental_baseline.json").read_text())["metrics"]
        self.assertEqual(baseline["baseline_organizations"],29)
        self.assertGreaterEqual(baseline["baseline_accessible_sources"]/baseline["baseline_sources"],POLICY["minimum_source_accessibility"])
        self.assertLess(baseline["baseline_qualified_source_recall"],POLICY["minimum_reference_recall"])
        self.assertEqual(baseline["history_hint_recall"],1.0)
        self.assertEqual(baseline["actual_web_requests"],0)
