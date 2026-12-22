"""Pinned historical-discovery replay; no web search or source refetch.

Model evaluation is separate from simulated capture revalidation. Earlier
Optimizely evidence is used only in this diagnostic, never weekly publication.
"""
import argparse
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

from .history import History,BASELINES
from .source_reliability_replay import read,record,POSITIVE
from .qualification_weekly_replay import tokens
from .facts import research_facts
from .qualification import qualify,consolidate_sources,quality_metrics
from .llm import settings
from .hybrid import run_vendor

ROOT=Path(__file__).resolve().parents[1]
START=date(2026,12,7);END=date(2026,12,13)
# Exact source/claim assessment labels, not supplied to the model.
NEGATIVE_TITLES={
    ("Salesforce","agentic AI deployment"),("Rezolve Ai","Rezolve Ai"),
    ("Algonomy","AI-Ready Data Foundation"),("Optimizely","digital experience platform offerings"),
    ("Adobe Target","Adobe Journey Optimizer"),("Kameleoon","guardrail metrics"),("MoEngage","MoEngage"),("Algonomy","ADA Global")}
SDK_URLS={"https://documentation.bloomreach.com/engagement/docs/flutter-sdk-release-notes",
          "https://documentation.bloomreach.com/engagement/docs/react-native-sdk-release-notes"}

def reference_set(previous):
    return {(f["company"],f["segment"],f["source_url"],f["published_at"]):f["title"] for f in previous["weekly-digest"]["findings"] if f["evidence_id"] in POSITIVE}

def key(f):
    return (f["company"],f["segment"],f["source_url"],f["published_at"])

def replay(paths,paid=False):
    prior,mid,latest=[read(p,BASELINES[i]) for p,i in zip(paths,(17039376484,17103610993,17514942720))]
    reference=reference_set(prior)
    if len(reference)!=7: raise ValueError("Unexpected benchmark")
    current=latest["weekly-digest"];health=latest["source-health"];tr=latest["research-trace"]
    if len(health)!=407 or current["week_start"]!=str(START) or current["week_end"]!=str(END): raise ValueError("Unexpected baseline")
    usage=latest["llm-usage"]
    with TemporaryDirectory() as tmp:
        h=History(Path(tmp)/"history.json",date(2026,12,22))
        for i,p in zip((17039376484,17103610993,17514942720),paths): h.ingest_artifact(p,i)
        h.save();h=History(h.path,date(2026,12,22))
        vendors=json.loads((ROOT/"site/vendors.json").read_text());cfg=json.loads((ROOT/"config/research.json").read_text())
        recalled=set()
        for company,segment in {(k[0],k[1]) for k in reference}:
            vendor=next(v for v in vendors if v["name"]==company)
            hosts={urlsplit(s["url"]).hostname for s in vendor["sources"]}
            hosts.update(urlsplit(u).hostname for _,u in cfg["alternatives"].get(company,[]))
            hints=h.candidates(company,segment,START,END,lambda u:urlsplit(u).hostname in hosts)
            recalled.update(k for k in reference if k[:2]==(company,segment) and any(x["url"]==k[2] for x in hints))
        # Exact missing Optimizely URL from the earlier artifact; the latest
        # capture lacks its HTML/link graph. Simulate successful current fetch
        # using captured source record, and separately simulate denial.
        opt=next(k for k in reference if k[0]=="Optimizely");r=record(prior,"d862df5a8b6496e91df65bc5")
        seen=[];presented=[];trace=[]
        vendor={"name":"Optimizely","segments":[opt[1]],"sources":[{"segment":opt[1],"url":"https://www.optimizely.com/company/press"}]}
        def fetch(c,u,hosts):
            seen.append(u)
            return {"url":u,"text":"Captured source response","links":[],"feeds":[],"evidence":[r] if u==opt[2] else []}
        def facts(c,s,rows,*a): presented.extend(x["evidence_id"] for x in rows);return [],[]
        with patch("intel.hybrid.research_facts",side_effect=facts):
            f,_,_=run_vendor(vendor,START,END,None,{},{"alternatives":{},"max_search_calls_per_vendor":0},[],trace,[],fetch=fetch,search=lambda *a:[],history=h)
        if f or presented!=[r["evidence_id"]] or opt[2] not in seen: raise ValueError("History recovery failed")
        metrics={"baseline_organizations":len(current["companies_attempted"]),"baseline_sources":len(health),
                 "baseline_accessible_sources":sum(x["status"]=="accessible" for x in health),
                 "baseline_source_errors":sum(x["status"]=="error" for x in health),
                 "baseline_tokens":tokens(usage),"baseline_search_tokens":tokens([u for u in usage if u["kind"]=="search"]),
                 "baseline_qualified_source_recall":len({key(f) for f in current["findings"]}&set(reference))/7,
                 "reference_sources":7,"history_hint_recall":len(recalled)/7,
                 "history_hints":len(h.hints),"optimizely_simulated_revalidation":True,"actual_web_requests":0}
        if recalled!=set(reference): raise ValueError("Lost known source history")
    result={"metrics":metrics,"reference_sources":[{"company":k[0],"segment":k[1],"source_url":k[2],"date":k[3],"prior_title":v} for k,v in reference.items()],
            "limitation":"Source hint recall and mock captured response are not live rediscovery. No raw source HTML or conditional HTTP headers were recorded in baseline."}
    if paid:
        config=settings();log=[];config["usage_log"]=log
        rows=[f for f in latest["qualification-audit"]["raw_findings"] if f["source_url"] not in SDK_URLS]
        events=[]
        for eid in ("97e0fdee50c4c0ebd13b366a","0078e68ca3ece57ef0c17e01"):
            r=record(latest,eid)
            # Literal H1 was not retained, so no synthetic title is injected.
            extracted,ev=research_facts("Bloomreach","Content Personalization",[r],START,END,config)
            rows.extend(extracted);events.extend(ev)
        rows.append(next(f for f in prior["qualification-audit"]["raw_findings"] if f["evidence_id"]=="d862df5a8b6496e91df65bc5"))
        qualified,held,ev=qualify(rows,config);findings,duplicates=consolidate_sources(qualified)
        matches={key(f) for f in findings}&set(reference)
        exact={key(f) for f in findings if key(f) in reference and f["title"].casefold()==reference[key(f)].casefold()}
        negative=[f for f in findings if (f["company"],f["title"]) in NEGATIVE_TITLES]
        metrics.update({"model_replay_qualified":len(findings),"model_replay_qualified_source_recall":len(matches)/7,
                        "model_replay_exact_prior_title_recall":len(exact)/7,"model_replay_known_negative_accepted":len(negative),
                        "model_replay_scored_source_precision":len(matches)/(len(matches)+len(negative)) if matches or negative else None,
                        "model_replay_prior_title_agreement":len(exact),
                        "model_replay_unscored_findings":len(findings)-len(matches)-len(negative),
                        "model_replay_tokens":tokens(log),"model_replay_web_calls":sum(u.get("web_tool_calls",0) or 0 for u in log),
                        "model_replay_qualification":quality_metrics(findings,held,duplicates)})
        result.update(findings=findings,held=held,events=events+ev,usage=log)
        # Precision on label subset only; exact product attribution still needs
        # independent assessment, especially the scope of the React Native SDK.
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument("--previous",type=Path,required=True);p.add_argument("--middle",type=Path,required=True);p.add_argument("--current",type=Path,required=True);p.add_argument("--model-replay",action="store_true")
    a=p.parse_args();r=replay([a.previous,a.middle,a.current],a.model_replay)
    out=Path("private_data/incremental-replay");out.mkdir(parents=True,exist_ok=True)
    (out/"replay.json").write_text(json.dumps(r,indent=2)+"\n")
    print(json.dumps(r["metrics"],indent=2),flush=True)
    return 1 if r["metrics"].get("model_replay_known_negative_accepted",0) or r["metrics"].get("model_replay_web_calls",0) else 0
if __name__=="__main__": raise SystemExit(main())
