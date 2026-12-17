"""Replay run 49878753630 from its pinned reviewed-evidence artifact only."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
from .llm import settings
from .qualification import qualify,consolidate_sources,quality_metrics

BASELINE=17039376484
SHA256="e6fefbdbc2f487299be076c43c6fc17389c15e8ded5ce35bd9fc221a9a1447e6"

def read_baseline(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=SHA256:
        raise ValueError("Weekly baseline artifact SHA256 mismatch")
    with ZipFile(path) as z:
        audit=json.loads(z.read("qualification-audit.json"))
        digest=json.loads(z.read("weekly-digest.json"))
        prior_usage=json.loads(z.read("llm-usage.json"))
    rows=audit["raw_findings"]
    if len(rows)!=17 or len(digest["findings"])!=8 or audit["metrics"]["cross_source_duplicates"]!=1 or audit["metrics"]["held"]!=8:
        raise ValueError("Unexpected weekly baseline")
    if any(f.get("pipeline")!="evidence_first" or not f.get("verified_claims") or not f.get("verified_evidence_spans") for f in rows):
        raise ValueError("Missing independently reviewed evidence")
    return rows,audit,digest,prior_usage

def tokens(rows):
    return sum((u.get("usage") or {}).get("total_tokens") or ((u.get("usage") or {}).get("input_tokens",0) or 0)+((u.get("usage") or {}).get("output_tokens",0) or 0) for u in rows)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--artifact",type=Path,required=True)
    args=p.parse_args()
    rows,audit,digest,prior_usage=read_baseline(args.artifact)
    labels=json.loads(Path(__file__).with_name("weekly_qualification_labels.json").read_text())
    ids={f["development_id"] for f in rows}
    if len(ids)!=17 or set(labels)!=ids: raise ValueError("Weekly regression labels mismatch")
    # Labels and previous output are not passed to qualification.
    config=settings();usage=[];config["usage_log"]=usage
    qualified,held,events=qualify(rows,config)
    findings,duplicates=consolidate_sources(qualified)
    metrics=quality_metrics(findings,held,duplicates)
    positive={k for k,v in labels.items() if v[0]=="positive"}
    negative={k for k,v in labels.items() if v[0]=="negative"}
    ambiguous={k for k,v in labels.items() if v[0]=="ambiguous"}
    accepted={f["development_id"] for f in qualified}
    prior_accepted={f["development_id"] for f in digest["findings"]}|{x["finding"]["development_id"] for x in audit["duplicates"]}
    prior_held={x["finding"]["development_id"] for x in audit["held"]}
    held_ids={x["finding"]["development_id"] for x in held}
    if (prior_accepted|prior_held)!=ids or prior_accepted&prior_held or (accepted|held_ids)!=ids or accepted&held_ids:
        raise ValueError("Incomplete or overlapping candidate decisions")
    tp=len(accepted&positive);fp=len(accepted&negative)
    prior_tp=len(prior_accepted&positive);prior_fp=len(prior_accepted&negative)
    def duplicate_pairs(items):
        return {frozenset((x["primary_development_id"],x["finding"]["development_id"])) for x in items}
    expected_duplicates=duplicate_pairs(audit["duplicates"])
    duplicate_match=duplicate_pairs(duplicates)==expected_duplicates
    previous_qualification=[u for u in prior_usage if u.get("kind","").startswith(("development_qualification","qualification_challenge"))]
    unique_ids={f["development_id"] for f in findings}
    prior_unique_ids={f["development_id"] for f in digest["findings"]}
    def precision(keys):
        scored=keys&(positive|negative)
        return len(keys&positive)/len(scored) if scored else None
    metrics.update({"unique_precision":precision(unique_ids),"previous_unique_precision":precision(prior_unique_ids),
                    "evaluation_coverage":len(labels),"provisional_positive_retained":tp,"provisional_positive_total":len(positive),
                    "provisional_negative_accepted":fp,"provisional_negative_total":len(negative),
                    "labeled_subset_precision":tp/(tp+fp) if tp+fp else None,"labeled_subset_recall":tp/len(positive),
                    "previous_precision":prior_tp/(prior_tp+prior_fp),"previous_recall":prior_tp/len(positive),
                    "ambiguous_candidates":len(ambiguous),"ambiguous_accepted":len(accepted&ambiguous),
                    "previous_qualification_tokens":tokens(previous_qualification),"qualification_tokens":tokens(usage),
                    "web_tool_calls":sum(u.get("web_tool_calls",0) for u in usage),"expected_duplicate_pair_retained":duplicate_match,
                    "research_observations_held":sum(x["qualification"]["kind"]=="research_observation" for x in held),
                    "challenger_model":config["qualification_challenger_model"],
                    "usage_by_stage":{k:tokens([u for u in usage if u.get("kind")==k]) for k in sorted({u["kind"] for u in usage if u.get("kind")})}})
    comparison=[{"development_id":k,"label":labels[k][0],"previous":"accepted" if k in prior_accepted else "held","current":"accepted" if k in accepted else "held"} for k in sorted(labels)]
    result={"artifact_id":BASELINE,"artifact_sha256":SHA256,"week_start":digest["week_start"],"week_end":digest["week_end"],
            "metrics":metrics,"findings":findings,"held":held,"duplicates":duplicates,"usage":usage,"events":events,
            "provisional_labels":labels,"comparison":comparison,"baseline_metrics":audit["metrics"]}
    out=Path("private_data/qualification-replay");out.mkdir(parents=True,exist_ok=True)
    (out/"weekly-qualification-replay.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(metrics),flush=True)
    return 0 if (metrics["unresolved"]==0 and tp==8 and fp==0 and metrics["ambiguous_accepted"]==0 and len(findings)==7
                 and duplicate_match and metrics["web_tool_calls"]==0 and metrics["research_observations_held"]>=1) else 1

if __name__=="__main__": raise SystemExit(main())
