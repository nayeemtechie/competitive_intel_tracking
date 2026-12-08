"""Replay exact captured evidence from a private weekly artifact, no crawling."""
import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from zipfile import ZipFile
from .facts import research_facts,claim_metrics
from .llm import settings,complete,ROOT
from .engineering import ENGINEERING_SEGMENTS
from .evidence import publication_valid
from .articles import engineering_record_valid

BASELINE_RUN=48133389129
BASELINE_ARTIFACT=16200661750
CASES={
 "52a64068a58a951350f28b4d":("bfcm-war-room","2026-12-04",False),
 "dda18dc088cdeedd2c1f9ce3":("option-standardization","2026-12-04",True),
 "3bd37aaa513acb1a6b09ce21":("treewalker","2026-12-02",True),
 "af843c482d6ef3ee0715568e":("webmcp","2026-12-01",True),
}
def load_records(path):
    with ZipFile(path) as z:
        names=[n for n in z.namelist() if n=="research-trace.json" or n=="private_data/research-trace.json"]
        if len(names)!=1 or z.getinfo(names[0]).file_size>20_000_000: raise ValueError("Expected bounded unique research trace")
        trace=json.loads(z.read(names[0]))
    rows={}
    for event in trace:
        if event.get("stage")!="evidence" or event.get("company")!="Shopify Engineering": continue
        for r in event.get("records",[]):
            eid=r.get("evidence_id")
            if eid not in CASES: continue
            slug,d,_=CASES[eid]
            if eid in rows or r.get("source_url")!="https://shopify.engineering/"+slug or r.get("published_at")!=d or not publication_valid(r) or not engineering_record_valid(r): raise ValueError("Invalid or duplicate captured evidence")
            rows[eid]=r
    if set(rows)!=set(CASES): raise ValueError("Missing baseline evidence")
    return rows
def replay(rows,config,ask=complete):
    results=[]
    for eid,(slug,d,required) in CASES.items():
        record=rows[eid]
        findings,events=research_facts("Shopify Engineering",ENGINEERING_SEGMENTS[1],[record],date(2026,12,1),date(2026,12,7),config,ask)
        coverage=next((x["records"][0] for x in events if x["stage"]=="extraction_coverage" and x["records"]),{})
        # BFCM is exploratory: explicit implementation signals must not be
        # silently excluded; unresolved is reported, not counted as pass.
        ok=bool(findings) and coverage.get("status")=="findings_verified" if required else coverage.get("status") in ("findings_verified","no_development_verified")
        results.append({"evidence_id":eid,"case":slug,"required_positive":required,"passed":ok,"coverage":coverage,"findings":findings,"diagnostics":events,"claim_metrics":claim_metrics(events),"text_sha256":hashlib.sha256(record["text"].encode()).hexdigest()})
    return results
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--artifact",required=True,type=Path)
    args=p.parse_args();rows=load_records(args.artifact)
    config=settings();usage=[];config["usage_log"]=usage
    results=replay(rows,config)
    out=ROOT/"private_data"/"engineering-replay";out.mkdir(parents=True,exist_ok=True)
    report={"baseline_run":BASELINE_RUN,"baseline_artifact":BASELINE_ARTIFACT,"provider":config["provider"],"model":config["model"],"cases":results,"passed":sum(x["passed"] for x in results),"total":len(results),"usage":usage,"notice":"Historical replay, private draft; no publication. No discovery or crawling."}
    (out/"replay-results.json").write_text(json.dumps(report,indent=2)+"\n")
    for x in results: print(x["case"],"PASS" if x["passed"] else "MISS",x["coverage"].get("status"),flush=True)
    return 0 if all(x["passed"] for x in results) else 1
if __name__=="__main__": raise SystemExit(main())
