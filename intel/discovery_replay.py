"""Offline source-decision replay; no collection, extraction or model calls.

The artifact captures source outcomes, not raw HTML or complete link graphs.
Replay only what was captured, not a simulated end-to-end weekly run.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from .discovery import candidate_skip_reason, clean_url
from .hybrid import run_vendor
from .qualification_weekly_replay import BASELINE, SHA256, tokens

ROOT=Path(__file__).resolve().parents[1]
RUN=49878753630

def replay(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=SHA256:
        raise ValueError("Unexpected baseline fingerprint")
    with ZipFile(path) as z:
        health=json.loads(z.read("source-health.json"))
        trace=json.loads(z.read("research-trace.json"))
        digest=json.loads(z.read("weekly-digest.json"))
        usage=json.loads(z.read("llm-usage.json"))
    errors=[x for x in health if x["status"]=="error"]
    skips=[{**x,"skip_reason":candidate_skip_reason(clean_url(x["url"]))}
           for x in errors if x["kind"] not in ("registry","alternative","explicit_feed")
           and candidate_skip_reason(clean_url(x["url"]))]
    cfg=json.loads((ROOT/"config/research.json").read_text())
    vendors=json.loads((ROOT/"site/vendors.json").read_text())
    vendor=next(v for v in vendors if v["name"]=="Adobe Target")
    name=vendor["name"]
    events=[x for x in trace if x.get("company")==name]
    records=[r for x in events if x["stage"]=="evidence" for r in x["records"]]
    by_url={}
    for r in records: by_url.setdefault(clean_url(r["source_url"]),[]).append(r)
    accessible={clean_url(x["url"]) for x in health if x["company"]==name and x["status"]=="accessible"}
    # Supply captured accessible followups, not fabricated discovery links.
    # The artifact doesn't record their original incoming edges/ranking.
    followups=[{"url":clean_url(x["url"]),"label":""} for x in health if x["company"]==name and x["kind"]=="followup" and x["status"]=="accessible"]
    primary=next(x["urls"] for x in events if x["stage"]=="web_search")
    fallback=next(x["urls"] for x in events if x["stage"]=="fallback_search")
    search_calls=[]; fetched=[]; presented=[]; replay_trace=[]; replay_usage=[]
    def fetch(c,url,hosts):
        if url not in accessible: raise AssertionError("Uncaptured source requested")
        fetched.append(url)
        return {"url":url,"text":"Captured accessible source","links":followups if url==vendor["sources"][0]["url"] else [],
                "feeds":[],"evidence":by_url.get(url,[]),"ingestion":"html"}
    def search(v,s,e,h,options,u):
        secondary=bool(options.get("fallback_search"));search_calls.append(secondary)
        return [{"url":x,"label":"Search result"} for x in (fallback if secondary else primary)]
    def facts(company,segment,rows,*args):
        presented.extend(r["evidence_id"] for r in rows)
        return [],[]
    def no_model(*args): raise AssertionError("Unexpected model request")
    from datetime import date
    with patch("intel.hybrid.research_facts",side_effect=facts):
        _,_,replay_errors=run_vendor(vendor,date.fromisoformat(digest["week_start"]),date.fromisoformat(digest["week_end"]),
                                    None,{},cfg,replay_usage,replay_trace,[],no_model,fetch,search)
    expected={r["evidence_id"] for r in records}
    actual=set(presented)
    # Only captured source-decision replay; no qualification outputs manufactured.
    metrics={"baseline_organizations":len(digest["companies_attempted"]),
             "baseline_source_attempts":len(health),"baseline_source_errors":len(errors),
             "baseline_accessible_sources":len(health)-len(errors),
             "baseline_error_types":dict(Counter(x["error_type"] for x in errors)),
             "unsupported_or_comment_candidates":len(skips),"other_source_errors_retained":len(errors)-len(skips),
             "baseline_search_calls":sum(x.get("search_calls",0) for x in trace if x.get("stage")=="discovery_metrics"),
             "baseline_total_tokens":tokens(usage),"baseline_search_tokens":tokens([u for u in usage if u.get("kind")=="search"]),
             "adobe_baseline_search_calls":next(x["search_calls"] for x in events if x["stage"]=="discovery_metrics"),"adobe_replayed_search_calls":len(search_calls),
             "adobe_captured_records":len(expected),"adobe_records_presented":len(actual),"adobe_missing_ids":sorted(expected-actual),
             "adobe_replay_errors":len(replay_errors),"replay_model_tokens":tokens(replay_usage),"actual_web_requests":0}
    skipped_keys={(x["company"],x["url"],x["kind"]) for x in skips}
    passed=(len(health)==386 and len(errors)==42 and len(skips)==7 and len(expected)>0 and actual==expected
            and search_calls==[False] and not replay_errors and not replay_usage
            and any(x["stage"]=="fallback_search_skipped" for x in replay_trace))
    return {"run_id":RUN,"artifact_id":BASELINE,"artifact_sha256":SHA256,"metrics":metrics,
            "skipped_baseline_candidates":skips,"other_baseline_errors":[x for x in errors if (x["company"],x["url"],x["kind"]) not in skipped_keys],
            "replay_trace":replay_trace,"passed":passed,
            "limitation":"Captured source outcomes/records only; no original HTML or complete link graph, no claim of live coverage or token savings."}

def main():
    p=argparse.ArgumentParser();p.add_argument("--artifact",type=Path,required=True);args=p.parse_args()
    result=replay(args.artifact)
    out=ROOT/"private_data/discovery-replay";out.mkdir(parents=True,exist_ok=True)
    (out/"discovery-replay.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result["metrics"],indent=2))
    return 0 if result["passed"] else 1

if __name__=="__main__": raise SystemExit(main())
