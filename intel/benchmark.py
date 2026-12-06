"""Manual component benchmarks. Direct mode tests downstream stages without search."""
import argparse
import json
from datetime import date,timedelta
from urllib.parse import urlsplit
from .hybrid import ROOT,run_vendor,search_preflight,retrieve
from .llm import settings,complete
from .research import decode,diagnostic,VERIFY
from .evidence import ANALYZE_IDS,validate_reference
from monitor.collector import Collector
from .discovery import clean_url,article_key
from .report import write_reports
from .structured import analyze_structured

def expected_match(case,f):
    return article_key(f["source_url"])==article_key(case["url"]) and f["published_at"]==case["date"] and all(k.casefold() in (f["title"]+" "+f["summary"]+" "+f["evidence_quote"]).casefold() for k in case["keywords"])

def direct(case,vendor,start,end,collector,config,cfg,fetch=retrieve,ask=complete):
    hosts={urlsplit(s["url"]).hostname for s in vendor["sources"]}
    hosts.update(urlsplit(url).hostname for _,url in cfg["alternatives"].get(vendor["name"],[]))
    stages={k:"not_run" for k in ("retrieval","date_extraction","analysis","reference_validation","evidence_review","expected_match")}
    row={"company":case["company"],"expected":case["feature"],"date":case["date"],"source":case["url"],"discovered":None,"accepted":False,"findings":[],"errors":[],"coverage":[],"stages":stages,"rejected":[]}
    stage="retrieval"
    try:
        page=fetch(collector,case["url"],hosts)
        stages[stage]="passed"
        stage="date_extraction"
        all_records=page.get("evidence",[])
        records=[r for r in all_records if str(start)<=r["published_at"]<=str(end)]
        row["coverage"].append({"company":case["company"],"url":page["url"],"status":"accessible","extracted_dates":sorted({r["published_at"] for r in all_records}),"date_origins":sorted({r["date_origin"] for r in all_records}),"in_window_count":len(records)})
        row["records"]=records
        if not records:
            stages[stage]="miss";return row
        stages[stage]="passed";stage="analysis"
        row["schema_diagnostics"]=[]
        raw=analyze_structured({"company":case["company"],"segment":vendor["segments"][0],"start":str(start),"end":str(end),"evidence":records},records,start,end,config,ask,row["schema_diagnostics"])
        for event in row["schema_diagnostics"]:
            row["rejected"].extend(event["issues"])
        if not raw and any(event["issues"] for event in row["schema_diagnostics"]):
            stages["analysis"]="passed"
            stages["reference_validation"]="miss"
            stages["expected_match"]="miss"
            return row
        if not isinstance(raw,list): raise ValueError("Expected findings array")
        stages[stage]="passed" if raw else "miss"
        for item in raw[:5]:
            stage="reference_validation"
            checked,reason=validate_reference(item,records,start,end)
            if not checked:
                row["rejected"].append(reason)
                if stages[stage]!="passed": stages[stage]="miss"
                continue
            stages[stage]="passed";stage="evidence_review"
            record=next(r for r in records if r["evidence_id"]==checked["evidence_id"])
            verdict=decode(ask(VERIFY,json.dumps({"company":case["company"],"finding":checked,"source_text":record["text"],"publication_date_evidence":record["date_quote"],"date_origin":record["date_origin"]}),config))
            if isinstance(verdict,dict) and verdict.get("accept") is True:
                stages[stage]="passed"
                row["findings"].append({**checked,"company":case["company"],"segment":vendor["segments"][0],"verification":"model_reviewed_requires_human_review"})
            else:
                if stages[stage]!="passed": stages[stage]="miss"
                row["rejected"].append("model evidence review rejected")
        stage="expected_match"
        row["accepted"]=any(expected_match(case,f) for f in row["findings"])
        stages[stage]="passed" if row["accepted"] else "miss"
    except Exception as exc:
        stages[stage]="error";row["errors"].append({"company":case["company"],**diagnostic(exc,stage),**getattr(exc,"safe_detail",{})})
    return row

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--company")
    p.add_argument("--mode",choices=("direct","targeted","blind"),default="direct")
    args=p.parse_args()
    cases=json.loads((ROOT/"config/benchmarks.json").read_text())
    cases=[c for c in cases if not args.company or c["company"].casefold()==args.company.casefold()]
    if not cases: p.error("Unknown benchmark company")
    vendors={v["name"]:v for v in json.loads((ROOT/"site/vendors.json").read_text())}
    cfg=json.loads((ROOT/"config/research.json").read_text());config=settings()
    usage=[];config["usage_log"]=usage
    cfg["search_preflight"]={"status":"not_required"} if args.mode=="direct" else search_preflight(cfg,usage)
    rows=[];trace=[];rejected=[]
    for case in cases:
        end=date.fromisoformat(case["date"]);start=end-timedelta(days=6)
        vendor=vendors[case["company"]];collector=Collector(timeout=15)
        if args.mode=="direct":
            row=direct(case,vendor,start,end,collector,config,cfg)
        else:
            local={**cfg}
            if args.mode=="targeted": local["benchmark_feature"]=case["feature"]
            t=[];rej=[]
            f,h,e=run_vendor(vendor,start,end,collector,config,local,usage,t,rej)
            trace.extend(t);rejected.extend(rej)
            key=article_key(case["url"])
            discovered=any(article_key(u)==key for x in t if x["stage"] in ("web_search","fallback_search") for u in x.get("urls",[]))
            retrieved=any(article_key(x["url"])==key and x["status"]=="accessible" for x in h)
            extracted=any(article_key(r["source_url"])==key and r["published_at"]==case["date"] for x in t if x["stage"]=="evidence" for r in x.get("records",[]))
            accepted=any(expected_match(case,x) for x in f)
            row={"company":case["company"],"expected":case["feature"],"date":case["date"],"source":case["url"],"discovered":discovered,"accepted":accepted,"findings":f,"errors":e,"coverage":h,"stages":{"search_discovery":"passed" if discovered else "miss","retrieval":"passed" if retrieved else "miss","date_extraction":"passed" if extracted else "miss","expected_match":"passed" if accepted else "miss"}}
        rows.append(row)
        print(case["company"],args.mode,"PASS" if row["accepted"] else "MISS",json.dumps(row["stages"]),flush=True)
    out=ROOT/"private_data"/"benchmarks";out.mkdir(parents=True,exist_ok=True)
    (out/"benchmark-results.json").write_text(json.dumps({"mode":args.mode,"preflight":cfg["search_preflight"],"cases":rows,"trace":trace,"rejected":rejected,"usage":usage,"passed":sum(x["accepted"] for x in rows),"total":len(rows)},indent=2))
    for i,row in enumerate(rows):
        dest=out/str(i+1);dest.mkdir(exist_ok=True)
        report={"week_start":str(date.fromisoformat(row["date"])-timedelta(days=6)),"week_end":row["date"],"findings":row["findings"],"coverage":row["coverage"],"errors":row["errors"],"companies_attempted":[row["company"]],"execution_status":"complete" if row["accepted"] else "partial","notice":"Historical benchmark only; not for publication. Human review required."}
        write_reports(report,dest)
    return 0 if all(x["accepted"] for x in rows) else 1
if __name__=="__main__": raise SystemExit(main())
