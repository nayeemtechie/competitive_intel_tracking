"""Replay captured, independently reviewed findings without retrieval."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
from .llm import settings
from .qualification import qualify,consolidate_sources,quality_metrics

BASELINE=16887789506
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--artifact",type=Path,required=True)
    args=p.parse_args()
    with ZipFile(args.artifact) as z:
        audit=json.loads(z.read("qualification-audit.json"))
    rows=audit["raw_findings"]
    if len(rows)!=23 or audit["metrics"]["unresolved"]!=17: raise ValueError("Unexpected baseline")
    if any(f.get("pipeline")!="evidence_first" or not f.get("verified_claims") or not f.get("verified_evidence_spans") for f in rows): raise ValueError("Missing reviewed evidence")
    config=settings(); usage=[];config["usage_log"]=usage
    qualified,held,events=qualify(rows,config)
    findings,duplicates=consolidate_sources(qualified)
    metrics=quality_metrics(findings,held,duplicates)
    # These are explicit provisional regression labels, not a human-labeled
    # precision estimate for every candidate. Ambiguous cases remain unscored.
    positive={("Bloomreach","native iOS SDK"),("Bloomreach","ExponeaSDK"),("Shopify Engineering","Storefront Renderer"),("Adobe Target","Adobe Target")}
    negative={("Rezolve Ai","Rezolve Ai"),("Insider One","Cookies"),("MoEngage","MoEngage"),("Salesforce","Missionforce Foundry"),("Kameleoon","Guardrail metrics")}
    def key(f): return f["company"],f["title"]
    accepted={key(f) for f in qualified}
    expected_positive=positive&{key(f) for f in rows}
    expected_negative=negative&{key(f) for f in rows}
    tp=len(accepted&expected_positive);fp=len(accepted&expected_negative)
    metrics.update({"provisional_positive_retained":tp,"provisional_positive_total":len(expected_positive),"provisional_negative_accepted":fp,"provisional_negative_total":len(expected_negative),"labeled_subset_precision":tp/(tp+fp) if tp+fp else None,"unlabeled_candidates":sum(key(f) not in positive|negative for f in rows),"qualification_tokens":sum((u.get("usage") or {}).get("total_tokens") or ((u.get("usage") or {}).get("input_tokens",0) or 0)+((u.get("usage") or {}).get("output_tokens",0) or 0) for u in usage),"baseline_qualification_tokens":24852,"web_tool_calls":sum(u.get("web_tool_calls",0) for u in usage)})
    out=Path("private_data/qualification-replay");out.mkdir(parents=True,exist_ok=True)
    result={"artifact_id":BASELINE,"artifact_sha256":hashlib.sha256(args.artifact.read_bytes()).hexdigest(),"metrics":metrics,"findings":findings,"held":held,"duplicates":duplicates,"events":events,"usage":usage,"baseline_metrics":audit["metrics"]}
    (out/"qualification-replay.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(metrics),flush=True)
    return 0 if metrics["unresolved"]==0 and tp==len(expected_positive) and fp==0 and metrics["web_tool_calls"]==0 else 1
if __name__=="__main__": raise SystemExit(main())
