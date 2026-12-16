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
    p.add_argument("--previous-artifact",type=Path,required=True)
    args=p.parse_args()
    fingerprint=hashlib.sha256(args.artifact.read_bytes()).hexdigest()
    if fingerprint!="f141f4d2f9b3565ac9cd993e801480e934812dddc063d894cb1251f15fd7ef34": raise ValueError("Baseline artifact SHA256 mismatch")
    with ZipFile(args.artifact) as z:
        audit=json.loads(z.read("qualification-audit.json"))
    rows=audit["raw_findings"]
    if len(rows)!=23 or audit["metrics"]["unresolved"]!=17: raise ValueError("Unexpected baseline")
    if any(f.get("pipeline")!="evidence_first" or not f.get("verified_claims") or not f.get("verified_evidence_spans") for f in rows): raise ValueError("Missing reviewed evidence")
    prior_hash=hashlib.sha256(args.previous_artifact.read_bytes()).hexdigest()
    if prior_hash!="7a29a5fffaa5da84d744eb9497a367bbde797da6524a9363d7379fc163013804": raise ValueError("Phase 9.1.2 replay artifact SHA256 mismatch")
    with ZipFile(args.previous_artifact) as z:
        prior=json.loads(z.read("qualification-replay.json"))
    prior_accepted=prior["findings"]+[x["finding"] for x in prior["duplicates"]]
    prior_rows=prior_accepted+[x["finding"] for x in prior["held"]]
    def evidence_key(f):
        return (f["development_id"],f["company"],f["segment"],f["title"],f["published_at"],f["source_url"],f["evidence_id"],f["verified_claims"],f["verified_evidence_spans"])
    if len(prior_rows)!=23 or {f["development_id"] for f in prior_rows}!={f["development_id"] for f in rows}: raise ValueError("Previous replay candidate mismatch")
    originals={f["development_id"]:evidence_key(f) for f in rows}
    if any(evidence_key(f)!=originals[f["development_id"]] for f in prior_rows): raise ValueError("Previous replay evidence mismatch")
    config=settings(); usage=[];config["usage_log"]=usage
    qualified,held,events=qualify(rows,config)
    findings,duplicates=consolidate_sources(qualified)
    metrics=quality_metrics(findings,held,duplicates)
    # These are explicit provisional regression labels, not a human-labeled
    # precision estimate for every candidate. Ambiguous cases remain unscored.
    labels=json.loads(Path(__file__).with_name("qualification_labels.json").read_text())
    positive={k for k,v in labels.items() if v[0]=="positive"}
    negative={k for k,v in labels.items() if v[0]=="negative"}
    ambiguous={k for k,v in labels.items() if v[0]=="ambiguous"}
    def key(f): return f["development_id"]
    if set(labels)!={key(f) for f in rows}: raise ValueError("Baseline labeled developments missing")
    accepted={key(f) for f in qualified}
    expected_positive=positive&{key(f) for f in rows}
    expected_negative=negative&{key(f) for f in rows}
    tp=len(accepted&expected_positive);fp=len(accepted&expected_negative)
    metrics.update({"provisional_positive_retained":tp,"provisional_positive_total":len(expected_positive),"provisional_negative_accepted":fp,"provisional_negative_total":len(expected_negative),"labeled_subset_precision":tp/(tp+fp) if tp+fp else None,"labeled_subset_recall":tp/len(expected_positive),"ambiguous_candidates":len(ambiguous),"ambiguous_accepted":len(accepted&ambiguous),"evaluation_coverage":len(labels),"previous_replay_tokens":prior["metrics"]["qualification_tokens"],"phase_9_1_1_tokens":26149,"qualification_tokens":sum((u.get("usage") or {}).get("total_tokens") or ((u.get("usage") or {}).get("input_tokens",0) or 0)+((u.get("usage") or {}).get("output_tokens",0) or 0) for u in usage),"baseline_qualification_tokens":24852,"web_tool_calls":sum(u.get("web_tool_calls",0) for u in usage)})
    prior_ids={f["development_id"] for f in prior_accepted}
    comparison=[{"development_id":k,"label":labels[k][0],"previous":"accepted" if k in prior_ids else "held","current":"accepted" if k in accepted else "held"} for k in sorted(labels)]
    metrics["previous_labeled_subset_precision"]=prior["metrics"]["labeled_subset_precision"]
    metrics["previous_labeled_subset_recall"]=prior["metrics"]["labeled_subset_recall"]
    metrics["challenger_model"]=config["qualification_challenger_model"]
    metrics["usage_by_stage"]={kind:sum((u.get("usage") or {}).get("total_tokens") or ((u.get("usage") or {}).get("input_tokens",0) or 0)+((u.get("usage") or {}).get("output_tokens",0) or 0) for u in usage if u.get("kind")==kind) for kind in sorted({u.get("kind") for u in usage if u.get("kind")})}
    out=Path("private_data/qualification-replay");out.mkdir(parents=True,exist_ok=True)
    result={"artifact_id":BASELINE,"artifact_sha256":fingerprint,"metrics":metrics,"findings":findings,"held":held,"duplicates":duplicates,"events":events,"usage":usage,"baseline_metrics":audit["metrics"],"provisional_labels":labels,"previous_replay_artifact_id":17035646457,"previous_replay_sha256":prior_hash,"comparison":comparison}
    (out/"qualification-replay.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(metrics),flush=True)
    return 0 if metrics["unresolved"]==0 and tp==len(expected_positive) and fp==0 and metrics["ambiguous_accepted"]==0 and metrics["web_tool_calls"]==0 and any(x["reason"]=="identical_change_support_cross_source" for x in duplicates) else 1
if __name__=="__main__": raise SystemExit(main())
