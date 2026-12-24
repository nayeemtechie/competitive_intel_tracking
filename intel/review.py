"""Turn a private weekly digest into a short review sheet, then publish the approved rows.

  python -m intel.review prepare DIGEST_DIR            writes private_data/review-<week>.json
  python -m intel.review apply DIGEST_DIR SHEET --confirm-reviewed
"""
import argparse
import hashlib
import json
from pathlib import Path
from . import publish
from .facts import NO_ARCHITECTURE, NO_OWNER_VALUE

ROOT=Path(__file__).resolve().parents[1]
EDITABLE=("title","summary","why_it_matters","priority","architecture","owner_value")
HELP=["Set decision to publish or skip for every row.",
      "The title usually needs rewriting: the pipeline uses the product name, not the news.",
      "why_it_matters is your own view, in one to three sentences. Published rows need it.",
      "priority: lead (one per week), notable or brief.",
      "held and unreadable_sources are for information. Held items cannot be published from here."]

def unreadable(health):
    """Vendors whose silence is not evidence: no dated page and no feed entry could be read."""
    vendors={x["company"] for x in health}
    readable={x["company"] for x in health if x.get("extracted_dates") or x.get("feed_entries")}
    return sorted(vendors-readable)

def load(folder,name,default):
    path=folder/(name+".json")
    return json.loads(path.read_text()) if path.is_file() else default

def digest_hash(folder): return hashlib.sha256((folder/"weekly-digest.json").read_bytes()).hexdigest()

def prepare(folder):
    digest=json.loads((folder/"weekly-digest.json").read_text())
    rows=[]
    for f in digest["findings"]:
        rows.append({"id":f["development_id"],"decision":"","company":f["company"],"published_at":f["published_at"],"source_url":f["source_url"],
                     "priority":"notable","title":f["title"],"why_it_matters":"","summary":f["summary"],
                     "architecture":"" if f["architecture"]==NO_ARCHITECTURE else f["architecture"],
                     "owner_value":"" if f["owner_value"]==NO_OWNER_VALUE else f["owner_value"]})
    held=[{"company":h["finding"]["company"],"title":h["finding"]["title"],"source_url":h["finding"]["source_url"],"reason":h["qualification"].get("kind")}
          for h in load(folder,"qualification-audit",{}).get("held",[])]
    return {"help":HELP,"week_start":digest["week_start"],"week_end":digest["week_end"],"digest_sha256":digest_hash(folder),
            "developments":rows,"held":held,"unreadable_sources":unreadable(load(folder,"source-health",[]))}

def apply(folder,sheet):
    """Return an approved digest. Evidence and qualification always come from the original."""
    if sheet.get("digest_sha256")!=digest_hash(folder): raise ValueError("The review sheet belongs to a different digest")
    digest=json.loads((folder/"weekly-digest.json").read_text())
    source={f["development_id"]:f for f in digest["findings"]}
    ids=[r["id"] for r in sheet["developments"]]
    if len(ids)!=len(set(ids)) or set(ids)!=set(source): raise ValueError("The sheet must list every development exactly once")
    kept=[]
    for row in sheet["developments"]:
        if row["decision"] not in ("publish","skip"): raise ValueError("Set publish or skip for "+row["company"]+": "+row["title"])
        if row["decision"]=="skip": continue
        if not all(str(row.get(k) or "").strip() for k in ("title","summary","why_it_matters")): raise ValueError("Title, summary and why_it_matters are required: "+row["company"])
        kept.append({**source[row["id"]],**{k:row.get(k,"") for k in EDITABLE},"status":"approved"})
    if not kept: raise ValueError("Nothing was marked publish")
    if sum(r["priority"]=="lead" for r in kept)>1: raise ValueError("Choose at most one lead")
    return {**digest,"status":"approved","findings":kept}

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("prepare");a.add_argument("folder",type=Path);a.add_argument("--out",type=Path)
    b=sub.add_parser("apply");b.add_argument("folder",type=Path);b.add_argument("sheet",type=Path);b.add_argument("--confirm-reviewed",action="store_true",required=True)
    args=p.parse_args()
    private=ROOT/"private_data";private.mkdir(exist_ok=True)
    if args.command=="prepare":
        sheet=prepare(args.folder);out=args.out or private/("review-"+sheet["week_end"]+".json")
        if (ROOT/"site").resolve() in out.resolve().parents: p.error("Review sheets must stay private")
        if out.exists(): p.error("Already exists, so your edits are safe: "+str(out))
        out.write_text(json.dumps(sheet,indent=2,ensure_ascii=False)+"\n")
        print(f'{len(sheet["developments"])} to review, {len(sheet["held"])} held, {len(sheet["unreadable_sources"])} vendors unreadable: {out}')
        return
    try: approved=apply(args.folder,json.loads(args.sheet.read_text()))
    except (ValueError,KeyError) as exc: p.error(str(exc))
    path=private/("approved-"+approved["week_end"]+".json");path.write_text(json.dumps(approved,indent=2)+"\n")
    publish.main([str(path),"--confirm-reviewed"])
if __name__=="__main__": main()
