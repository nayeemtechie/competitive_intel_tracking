"""Explicit human-reviewed weekly digest export."""
import argparse
import json
from pathlib import Path
from datetime import date
from urllib.parse import urlsplit
from .engineering import medium_scope, source_policy
from .readiness import traceable

ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser()
    p.add_argument("reviewed",type=Path)
    p.add_argument("--confirm-reviewed",action="store_true",required=True)
    args=p.parse_args()
    digest=json.loads(args.reviewed.read_text())
    if digest.get("status")!="approved":
        p.error("Digest must be explicitly approved")
    if digest.get("pipeline_stage")!="full":
        p.error("Only a full pipeline digest can be published")
    start=date.fromisoformat(digest["week_start"])
    end=date.fromisoformat(digest["week_end"])
    if start>end:
        p.error("Invalid date window")
    vendors={v["name"]:v for v in json.loads((ROOT/"site/vendors.json").read_text())}
    public=[]
    for item in digest["findings"]:
        if item.get("status")!="approved":
            p.error("Every included item must be approved")
        if not traceable(item):
            p.error("Every included item requires verified evidence and independent qualification")
        company=item["company"]
        if company not in vendors or item["segment"] not in vendors[company]["segments"]:
            p.error("Unknown vendor or segment")
        url=urlsplit(item["source_url"])
        if url.scheme!="https" or not url.hostname or url.username or url.password:
            p.error("Invalid evidence URL")
        if not medium_scope(item["source_url"],source_policy(vendors[company])):
            p.error("Source outside configured publication scope")
        if not start<=date.fromisoformat(item["published_at"])<=end:
            p.error("Article outside digest window")
        keys=("company","segment","title","summary","architecture","owner_value","maturity","published_at","source_url","status")
        row={k:item[k] for k in keys}
        if item.get("technology_topics"): row["technology_topics"]=item["technology_topics"]
        if item.get("intelligence_type"): row["intelligence_type"]=item["intelligence_type"]
        public.append(row)
    path=ROOT/"site/updates.json"
    old=json.loads(path.read_text())
    merged={(x["company"],x["title"],x["published_at"]):x for x in old}
    merged.update({(x["company"],x["title"],x["published_at"]):x for x in public})
    path.write_text(json.dumps(list(merged.values()),indent=2)+"\n")
    archive=ROOT/"site/digests"
    archive.mkdir(exist_ok=True)
    (archive/(str(end)+".json")).write_text(json.dumps({"week_start":str(start),"week_end":str(end),"findings":public},indent=2)+"\n")
    print("Approved content exported; commit through a publication pull request.")
if __name__=="__main__":
    main()
