"""Offline, read-only operational acceptance of private weekly artifacts."""
import argparse
import hashlib
import json
import math
import os
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
AXES = {"novelty", "relevance", "attribution"}

def read(path):
    return json.loads(Path(path).read_text())

def ratio(n, d):
    return n / d if d else None

def number(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0

def traceable(f):
    """Structural gate, not an independent semantic review."""
    try:
        url = urlsplit(f["source_url"])
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            return False
        if not f["development_id"] or not f["evidence_id"]:
            return False
        spans = {s["id"]: s["text"] for s in f["verified_evidence_spans"]}
        claims = {c["claim_id"]: c for c in f["verified_claims"]}
        if len(spans) != len(f["verified_evidence_spans"]) or len(claims) != len(f["verified_claims"]):
            return False
        if not claims or not spans or any(not c["span_ids"] or any(not spans.get(s) for s in c["span_ids"]) for c in claims.values()):
            return False
        if not {"product", "change"} <= {c["kind"] for c in claims.values()}:
            return False
        q = f["qualification"]
        if q["status"] != "qualified":
            return False
        for decision in (q, q["challenge"]):
            if decision["axes"] != {a:"supported" for a in AXES}:
                return False
            anchors = decision["anchors"]
            if {a["axis"] for a in anchors} != AXES or len(anchors) != 3:
                return False
            for a in anchors:
                if a["span_id"] not in claims[a["claim_id"]]["span_ids"] or spans[a["span_id"]] != a["quote"]:
                    return False
        return True
    except (KeyError, TypeError, ValueError, AttributeError):
        return False

def assess(digest, vendors, policy, review=None, provenance=None):
    """Never contact sources/providers or change any digest/approval state."""
    provenance = provenance or {}
    checks = {}
    def check(name, passed, detail):
        checks[name] = {"status":"unverified" if passed is None else "pass" if passed else "fail", "detail":detail}
    expected = {v["name"] for v in vendors}
    metadata = {k:provenance.get(k) for k in ("run_id","event","commit_sha","workflow_result","research_outcome","digest_sha256")}
    if not digest:
        check("artifact_available", False, "No full weekly digest available")
        return {"status":"not_ready","checks":checks,"provenance":metadata,"metrics":{}}
    check("artifact_available", True, "Full digest file supplied")
    stage = digest.get("pipeline_stage")
    attempted = digest.get("companies_attempted", [])
    check("organization_scope", bool(expected) and len(attempted)==len(expected) and set(attempted)==expected,
          {"attempted":len(set(attempted)), "expected":len(expected), "missing":sorted(expected-set(attempted))})
    try:
        start, end = date.fromisoformat(digest["week_start"]), date.fromisoformat(digest["week_end"])
        valid_window = end-start==timedelta(days=6) and end.weekday()==6
    except (KeyError, TypeError, ValueError):
        valid_window = False
    scheduled = provenance.get("event") == "schedule"
    check("scheduled_full_week", stage=="full" and valid_window and scheduled if provenance.get("event") else None,
          {"stage":stage,"scheduled":scheduled,"week_start":digest.get("week_start"),"week_end":digest.get("week_end")})
    research_outcome = provenance.get("research_outcome")
    outcome = provenance.get("workflow_result")
    check("research_step_success", research_outcome=="success" if research_outcome else outcome=="success" if outcome else None, research_outcome or outcome or "Research step not verified")
    check("workflow_success", outcome=="success" if outcome else None, outcome or "Verify workflow result in GitHub")
    coverage = digest.get("coverage", [])
    accessed = sum(x.get("status")=="accessible" for x in coverage)
    errors = sum(x.get("status")=="error" for x in coverage)
    accessible_orgs = {x.get("company") for x in coverage if x.get("status")=="accessible"}
    accessibility = ratio(accessed,len(coverage))
    check("source_accessibility", accessibility>=policy["minimum_source_accessibility"] and accessed+errors==len(coverage) if accessibility is not None else False,
          {"accessible":accessed,"attempted":len(coverage),"failures":errors,"ratio":accessibility})
    check("per_organization_access", expected<=accessible_orgs, {"without_accessible_source":sorted(expected-accessible_orgs)})
    q = digest.get("qualification_metrics", {})
    ex = digest.get("extraction_coverage", [])
    unresolved = q.get("unresolved")
    unresolved_records = [x.get("unresolved_records") for x in ex]
    valid_counters = type(unresolved) is int and unresolved>=0 and all(type(n) is int and n>=0 for n in unresolved_records)
    check("pipeline_integrity", valid_counters and unresolved==0 and not any(unresolved_records) and digest.get("execution_status") in ("complete","partial") if stage=="full" else False,
          {"execution_status":digest.get("execution_status"),"unresolved_qualification":unresolved,"unresolved_extraction":sum(n for n in unresolved_records if type(n) is int)})
    usage = digest.get("provider_usage")
    cost = usage.get("estimated_cost_usd") if isinstance(usage,dict) else None
    tokens = usage.get("total_tokens") if isinstance(usage,dict) else None
    valid_usage = None
    if isinstance(usage,dict):
        limits = usage.get("limits",{})
        calls = usage.get("calls_by_vendor")
        overrides = limits.get("vendor_overrides",{})
        base_limit = limits.get("max_api_calls_per_vendor")
        valid_usage = (number(cost) and number(tokens) and number(limits.get("max_estimated_cost_usd"))
                       and number(limits.get("max_total_tokens")) and number(base_limit)
                       and cost<=limits["max_estimated_cost_usd"] and tokens<=limits["max_total_tokens"]
                       and usage.get("status")=="within_budget" and usage.get("blocked_calls")==[]
                       and isinstance(calls,dict) and all(v in expected and number(n) and number(overrides.get(v,base_limit)) and n<=overrides.get(v,base_limit) for v,n in calls.items()))
    check("provider_budget", valid_usage, {"estimated_cost_usd":cost,"accounted_tokens":tokens,"blocked_calls":len(usage.get("blocked_calls",[])) if isinstance(usage,dict) else None})
    findings = digest.get("findings", [])
    ids = [f.get("development_id") for f in findings]
    traced = sum(traceable(f) for f in findings)
    check("evidence_traceability", traced==len(findings) and len(set(ids))==len(ids) if findings else None,
          {"traceable":traced,"findings":len(findings),"note":"Structural validation only"})
    check("private_draft", digest.get("status")=="draft" and all(x.get("status")=="draft" for x in findings), "No approval performed by the assessment")
    # An independent reviewer must bind labels to the exact artifact, not to
    # another week, title-only matches, synthetic fixtures, or model verdicts.
    precision = recall = None
    review_valid = bool(review and provenance.get("digest_sha256") and review.get("digest_sha256")==provenance["digest_sha256"]
                        and isinstance(review.get("reviewer"),str) and review["reviewer"].strip()
                        and review.get("independently_reviewed") is True)
    labels = review.get("labels",{}) if review_valid else {}
    references = review.get("references",[]) if review_valid else []
    if isinstance(labels,dict) and labels and set(labels)<=set(ids) and all(v in ("positive","negative") for v in labels.values()):
        if len(labels)>=min(policy["minimum_precision_sample"],len(findings)):
            precision = ratio(sum(v=="positive" for v in labels.values()),len(labels))
    if isinstance(references,list) and len(references)>=policy["minimum_reference_sample"]:
        refs = [r.get("reference_id") for r in references if isinstance(r,dict)]
        matches = [r.get("matched_development_id") for r in references if isinstance(r,dict) and r.get("matched_development_id") is not None]
        # Each independently curated positive maps to at most one verified
        # positive development. Unmatched reference = explicit null.
        if (len(refs)==len(references)==len(set(refs)) and all(isinstance(r,str) and r.strip() for r in refs)
            and all(isinstance(r,dict) and "matched_development_id" in r and isinstance(r.get("source_url"),str) and r["source_url"].startswith("https://") for r in references)
            and len(matches)==len(set(matches)) and all(labels.get(m)=="positive" for m in matches)):
            recall = ratio(len(matches),len(references))
    check("independent_precision", precision>=policy["minimum_precision"] if precision is not None else None,
          {"ratio":precision,"sample_size":len(labels) if isinstance(labels,dict) else 0})
    check("known_development_recall", recall>=policy["minimum_reference_recall"] if recall is not None else None,
          {"ratio":recall,"reference_size":len(references) if isinstance(references,list) else 0})
    status = "not_ready" if any(c["status"]=="fail" for c in checks.values()) else "pending_review" if any(c["status"]=="unverified" for c in checks.values()) else "ready"
    handoff=digest.get("scheduler_intake",{})
    scheduler_metrics={}
    if isinstance(handoff,dict) and handoff.get("mode") in ("off","shadow","preferred"):
        scheduler_metrics={"scheduler_mode":handoff["mode"],"scheduler_handoff_status":handoff.get("status") if handoff.get("status") in ("available","unavailable","disabled") else None,
                           "scheduler_candidate_urls":handoff.get("candidate_urls") if type(handoff.get("candidate_urls")) is int else None,
                           "scheduler_routed_segments":sum(x.get("decision")=="scheduler" for x in handoff.get("routes",[]) if isinstance(x,dict)),
                           "scheduler_fallback_segments":sum(x.get("decision")=="fallback" for x in handoff.get("routes",[]) if isinstance(x,dict))}
    return {"status":status,"checks":checks,"provenance":metadata,"week_start":digest.get("week_start"),"week_end":digest.get("week_end"),
            "metrics":{"organizations":len(set(attempted)),"qualified_findings":len(findings),"source_accessibility":accessibility,"estimated_cost_usd":cost,"accounted_tokens":tokens,"independent_precision":precision,"reference_recall":recall,**scheduler_metrics}}

def consecutive_ready(previous,current):
    """Only two distinct consecutive, scheduled, reviewed full runs qualify."""
    if any(r.get("status")!="ready" or not r.get("checks") or any(c.get("status")!="pass" for c in r["checks"].values()) for r in (previous,current)):
        return False
    a,b = previous.get("provenance",{}),current.get("provenance",{})
    if any(p.get("event")!="schedule" or p.get("workflow_result")!="success" or not p.get("run_id") or not p.get("digest_sha256") for p in (a,b)):
        return False
    if a["run_id"]==b["run_id"] or a["digest_sha256"]==b["digest_sha256"]:
        return False
    try:
        return date.fromisoformat(current["week_end"])-date.fromisoformat(previous["week_end"])==timedelta(days=7)
    except (KeyError,ValueError,TypeError):
        return False

def summary(result):
    m=result["metrics"]
    lines=["## Production readiness — "+result["status"].replace("_"," "), "",
           "Private diagnostic only; never authorizes publication or release.", "",
           "| Check | Status |","|---|---|"]
    lines += [f"| {name.replace('_',' ')} | {c['status']} |" for name,c in result["checks"].items()]
    lines += ["","| Metric | Value |","|---|---|"]
    for k,v in m.items():
        display="unverified" if v is None else (f"${v:.2f}" if k=="estimated_cost_usd" else f"{v:.1%}" if k in ("source_accessibility","independent_precision","reference_recall") else str(v))
        lines.append(f"| {k.replace('_',' ')} | {display} |")
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--digest",type=Path,required=True)
    p.add_argument("--review",type=Path)
    p.add_argument("--previous",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--run-id",default=os.getenv("GITHUB_RUN_ID"))
    p.add_argument("--event",default=os.getenv("GITHUB_EVENT_NAME"))
    p.add_argument("--commit-sha",default=os.getenv("GITHUB_SHA"))
    p.add_argument("--research-outcome",choices=("success","failure","cancelled","skipped"))
    p.add_argument("--workflow-result",choices=("success","failure","cancelled","skipped"))
    p.add_argument("--step-summary",action="store_true")
    a=p.parse_args()
    raw=a.digest.read_bytes() if a.digest.is_file() else None
    result=assess(json.loads(raw) if raw else None,read(ROOT/"site/vendors.json"),read(ROOT/"config/production_acceptance.json"),
                  read(a.review) if a.review else None,{"run_id":a.run_id,"event":a.event,"commit_sha":a.commit_sha,
                  "workflow_result":a.workflow_result,"research_outcome":a.research_outcome,"digest_sha256":hashlib.sha256(raw).hexdigest() if raw else None})
    if a.previous:
        result["two_run_operational_gate"]=consecutive_ready(read(a.previous),result)
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/"production-readiness.json").write_text(json.dumps(result,indent=2)+"\n")
    report=summary(result)
    (a.out/"production-readiness.md").write_text(report)
    # Human annotations may contain source details; job summary contains only
    # fixed gate names and numeric metrics, not reviewer text or private claims.
    if a.step_summary and os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as out:
            out.write(report)
    print(report)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
