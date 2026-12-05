"""Opt-in live benchmark: discover blind, then compare to known expectations."""
import argparse
import json
from datetime import date,timedelta
from .hybrid import ROOT,run_vendor,search_preflight
from .llm import settings
from monitor.collector import Collector
from .discovery import clean_url
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--company")
    args=p.parse_args()
    cases=json.loads((ROOT/"config/benchmarks.json").read_text())
    cases=[c for c in cases if not args.company or c["company"].casefold()==args.company.casefold()]
    if not cases: p.error("Unknown benchmark company")
    vendors={v["name"]:v for v in json.loads((ROOT/"site/vendors.json").read_text())}
    cfg=json.loads((ROOT/"config/research.json").read_text()); config=settings()
    usage=[]; config["usage_log"]=usage
    cfg["search_preflight"]=search_preflight(cfg,usage)
    rows=[]; trace=[]; rejected=[]
    for case in cases:
        end=date.fromisoformat(case["date"]); start=end-timedelta(days=6)
        f,h,e=run_vendor(vendors[case["company"]],start,end,Collector(timeout=15),config,cfg,usage,trace,rejected)
        target=clean_url(case["url"])
        matched=[x for x in f if clean_url(x["source_url"])==target and x["published_at"]==case["date"] and
                 all(k.casefold() in (x["title"]+" "+x["summary"]+" "+x["evidence_quote"]).casefold() for k in case["keywords"])]
        rows.append({"company":case["company"],"expected":case["feature"],"date":case["date"],"source":target,
                     "discovered":any(clean_url(x["url"])==target and x["status"]=="accessible" for x in h),
                     "accepted":bool(matched),"findings":f,"errors":e,"coverage":h})
        print(case["company"],"PASS" if matched else "MISS",flush=True)
    out=ROOT/"private_data"/"benchmarks"; out.mkdir(parents=True,exist_ok=True)
    (out/"benchmark-results.json").write_text(json.dumps({"preflight":cfg["search_preflight"],"cases":rows,"trace":trace,"rejected":rejected,"usage":usage},indent=2))
    return 0 if all(x["accepted"] for x in rows) else 1
if __name__=="__main__": raise SystemExit(main())
