"""Compare captured evidence and replay targeted review/qualification only."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from .facts import check_claim,review_claims,synthesize
from .spans import evidence_spans
from .engineering import engineering_relevant,technology_topics
from .consolidation import development_id
from .qualification import qualify,consolidate_sources,quality_metrics
from .qualification_weekly_replay import tokens,SHA256
from .llm import settings,complete

LATEST_SHA="f4c15a18acc096b2c67c05f539da81b631e4feb11edbbeaa7ac1f02aab98d814"
FLUTTER="97e0fdee50c4c0ebd13b366a"
OPTIMIZELY="d862df5a8b6496e91df65bc5"
AIRBNB="b17d817c1b94e071d3ced2f9"
# Exact captured positive evidence records from the Phase 9.1.4 adjudication.
POSITIVE={"17f81b48f7e3e3dabe242199",FLUTTER,"8fa900c517dd776eddb5c265","4c27122ebb30d5357ce837b1",
          "89abb7760faa0f76d8618890",OPTIMIZELY,"2f5c1d475cac4c14fe0f9e36"}
# Evidence-backed negative candidates: survey, operational stats, recognition,
# existing capability, unrelated image editing and four sibling Adobe products.
NEGATIVE={"df065be264031fb1da18b6200","dc8ab1d5831ed6169b626adb1","d8055148e171f0e82cdf2c134",
          "de3c57539241c5f6d88327c96","de292fe21c0b69285d711c3fd","df8b8e551e7a44903863943e4",
          "db5842dd8194190208ce7f68d","dc5606f81c3ae46a3b983bff0","d6f17fd5a2edfadb7ba1f2984"}
# Constructor/Algonomy novelty is less certain; Airbnb technical safety study
# may or may not meet adjacent engineering scope. Report separately.

def read(path,sha):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=sha: raise ValueError("Artifact fingerprint mismatch")
    with ZipFile(path) as z:
        return {k:json.loads(z.read(k+".json")) for k in ("research-trace","source-health","weekly-digest","qualification-audit","llm-usage")}

def record(data,eid):
    return next(r for e in data["research-trace"] if e.get("stage")=="evidence" for r in e["records"] if r["evidence_id"]==eid)

def captured_claims(data,eid):
    r=record(data,eid)
    event=next(x for x in data["research-trace"] if x.get("stage")=="fact_review" and x["evidence_id"]==eid)
    spans={s["id"]:s for s in evidence_spans(r)}
    claims=[]
    for c in event["accepted_claim_details"]+event["rejected_claims"]:
        claim,why=check_claim({k:c[k] for k in ("kind","text","span_ids")},r,spans)
        if not claim or claim["claim_id"]!=c["claim_id"]: raise ValueError(why or "Claim identity mismatch")
        claims.append(claim)
    return r,event,spans,claims

def make_finding(r,claims,spans,company,segment,engineering=False):
    f=synthesize(r,claims,spans)
    if not f: return None
    facts=" ".join(c["text"] for c in claims if c["kind"]!="potential_value")
    if engineering and not engineering_relevant(facts): return None
    f.update(company=company,segment=segment,technology_topics=technology_topics(facts),intelligence_type="engineering" if engineering else "product")
    if engineering:
        f["maturity"]="unknown";f["field_claim_ids"]["maturity"]=[]
    f["development_id"]=development_id(f);f["consolidated_group_ids"]=[f["development_id"]]
    return f

def run(previous,current,config,ask=complete):
    usage=[];config={**config,"usage_log":usage};events=[]
    prior=previous["weekly-digest"];latest=current["weekly-digest"]
    if (prior["week_start"],prior["week_end"])!=(latest["week_start"],latest["week_end"]): raise ValueError("Date window mismatch")
    latest_raw=current["qualification-audit"]["raw_findings"]
    if len(latest_raw)!=17 or len(latest["findings"])!=5: raise ValueError("Unexpected baseline")
    if any(f.get("pipeline")!="evidence_first" or not f.get("verified_claims") for f in latest_raw): raise ValueError("Unverified candidate")
    # Fresh bounded independent review on exact captured Flutter claims.
    r,original,spans,claims=captured_claims(current,FLUTTER)
    accepted,issues=review_claims(claims,r,spans,config,ask,events)
    flutter=make_finding(r,accepted,spans,"Bloomreach","Content Personalization")
    # Use only previously independently verified Optimizely announcement;
    # this establishes review/qualification recall, not live source recovery.
    optimizely=next(f for f in previous["qualification-audit"]["raw_findings"] if f["evidence_id"]==OPTIMIZELY)
    # Airbnb's actual previous independent review accepted every claim. Do
    # not invent a conclusion: route the captured claims through qualification.
    r,original_air,spans,claims=captured_claims(current,AIRBNB)
    if original_air["rejected_claims"] or len(claims)!=original_air["accepted_claims"]: raise ValueError("Airbnb review not complete")
    airbnb=make_finding(r,claims,spans,"Airbnb Engineering & Data Science","Adjacent Commerce Engineering",True)
    rows=latest_raw+[f for f in (flutter,optimizely,airbnb) if f]
    # Labels are never passed to the model.
    qualified,held,qualification_events=qualify(rows,config,ask)
    findings,duplicates=consolidate_sources(qualified)
    positive_ids={f["development_id"] for f in rows if f["evidence_id"] in POSITIVE and f["development_id"] not in NEGATIVE
                  and (f["evidence_id"]!= "89abb7760faa0f76d8618890" or f["title"]=="Adobe Target")}
    # Explicit IDs for negatives prevent a sibling product from inheriting
    # a positive record label merely by sharing a page.
    present={f["evidence_id"] for f in findings if f["development_id"] in positive_ids}
    negatives={f["development_id"] for f in qualified}&NEGATIVE
    ambiguous={f["development_id"] for f in rows}-positive_ids-NEGATIVE
    accepted_ambiguous={f["development_id"] for f in qualified}&ambiguous
    base_tokens=tokens(current["llm-usage"]);search_tokens=tokens([u for u in current["llm-usage"] if u["kind"]=="search"])
    metrics={**quality_metrics(findings,held,duplicates),"previous_provisional_positive_total":7,"latest_positive_retained":5,
         "replayed_positive_retained":len(present),"labeled_recall":len(present)/7,"latest_labeled_recall":5/7,
         "labeled_precision":len(present)/(len(present)+len(negatives)) if present or negatives else None,
         "known_negative_accepted":len(negatives),"ambiguous_candidates":len(ambiguous),"ambiguous_accepted":len(accepted_ambiguous),
         "flutter_independent_review_recovered":bool(flutter),"flutter_review_issues":issues,
         "airbnb_routed_to_qualification":bool(airbnb),"airbnb_accepted":bool(airbnb and any(f["development_id"]==airbnb["development_id"] for f in qualified)),
         "baseline_total_tokens":base_tokens,"baseline_search_tokens":search_tokens,"replay_tokens":tokens(usage),
         "baseline_accessible_sources":sum(h["status"]=="accessible" for h in current["source-health"]),
         "baseline_source_errors":sum(h["status"]=="error" for h in current["source-health"]),
         "web_tool_calls":sum(u.get("web_tool_calls",0) or 0 for u in usage)}
    return {"metrics":metrics,"positive_evidence_missing":sorted(POSITIVE-present),"negative_ids_accepted":sorted(negatives),
            "ambiguous_ids_accepted":sorted(accepted_ambiguous),"findings":findings,"held":held,"duplicates":duplicates,
            "review_events":events,"qualification_events":qualification_events,"usage":usage,
            "limitation":"Captured evidence/claims only. Optimizely is supplied from the earlier run; no live source coverage or token savings inferred. Ambiguous cases are not scored."}

def main():
    p=argparse.ArgumentParser();p.add_argument("--previous",type=Path,required=True);p.add_argument("--current",type=Path,required=True);args=p.parse_args()
    result=run(read(args.previous,SHA256),read(args.current,LATEST_SHA),settings())
    out=Path("private_data/source-reliability-replay");out.mkdir(parents=True,exist_ok=True)
    (out/"replay.json").write_text(json.dumps(result,indent=2)+"\n")
    m=result["metrics"];print(json.dumps(m,indent=2),flush=True)
    return 0 if m["replayed_positive_retained"]==7 and m["known_negative_accepted"]==0 and m["unresolved"]==0 and m["web_tool_calls"]==0 and m["airbnb_routed_to_qualification"] else 1

if __name__=="__main__": raise SystemExit(main())
