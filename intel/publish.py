"""Explicit human-reviewed weekly digest export, correction and retraction.

site/updates.json is the single source of truth. Weekly archives in
site/digests are always derived from it, so a correction or retraction can
never leave a stale copy behind.
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from datetime import date
from urllib.parse import urlsplit
from .engineering import medium_scope, source_policy
from .facts import NO_ARCHITECTURE, NO_OWNER_VALUE
from .readiness import traceable
from .build_site import PRIORITY

ROOT=Path(__file__).resolve().parents[1]
LEGACY="legacy-"
REQUIRED=("company","segment","title","summary","maturity","published_at","source_url","status")
# Pipeline filler for "nothing was documented". True, but not worth publishing.
PLACEHOLDERS={"architecture":NO_ARCHITECTURE,"owner_value":NO_OWNER_VALUE}

EDITORIAL=("slug","why_it_matters","priority")

def source_key(row):
    return tuple(row[k] for k in ("company","segment","source_url","published_at"))

def title_key(row):
    return (row["company"],row.get("title"),row["published_at"])

def legacy_id(row):
    """Stable ID for records published before development IDs were exported."""
    raw=json.dumps([*source_key(row),row.get("title")],ensure_ascii=False,separators=(",",":"))
    return LEGACY+hashlib.sha256(raw.encode()).hexdigest()[:24]

def slugify(row):
    text=re.sub(r"[^a-z0-9]+","-",(row["company"]+" "+row["title"]).lower()).strip("-")
    return text[:80].rsplit("-",1)[0].strip("-") if len(text)>80 else text

def add_slugs(rows):
    """Permanent page address: assigned once, then kept through corrections."""
    used={x["slug"] for x in rows if x.get("slug")}
    for x in rows:
        if x["status"]!="approved" or x.get("slug"): continue
        base=slugify(x) or "development"; slug=base
        if slug in used: slug=base+"-"+x["published_at"]
        if slug in used: slug=base+"-"+x["id"].removeprefix(LEGACY)[:12].lower()
        if slug in used: raise ValueError("Could not assign a unique address: "+x["id"])
        x["slug"]=slug; used.add(slug)
    return rows

def public_row(item):
    row={"id":item["development_id"],**{k:item[k] for k in REQUIRED}}
    for key,placeholder in PLACEHOLDERS.items():
        value=(item.get(key) or "").strip()
        if value and value!=placeholder: row[key]=value
    if item.get("priority") and item["priority"] not in PRIORITY: raise ValueError("Unknown priority: "+str(item["priority"]))
    for key in ("technology_topics","intelligence_type","why_it_matters","priority"):
        if item.get(key): row[key]=item[key]
    return row

def merge(old,new):
    """Update in place by ID. Returns (rows, warnings); raises ValueError on a retracted ID."""
    rows=[{"id":x.get("id") or legacy_id(x),**{k:v for k,v in x.items() if k!="id"}} for x in old]
    warnings=[]; claimed=set()  # rows already written by this export
    incoming=Counter(source_key(x) for x in new)
    for item in new:
        match=next((i for i,x in enumerate(rows) if x["id"]==item["id"]),None)
        if match is None:
            # A pipeline rerun can assign a new ID to an unchanged development.
            match=next((i for i,x in enumerate(rows) if i not in claimed and x["status"]=="approved" and title_key(x)==title_key(item)),None)
        if match is None:
            # Pre-ID records: adopt only when the source match is unambiguous.
            same=[i for i,x in enumerate(rows) if i not in claimed and x["id"].startswith(LEGACY) and x["status"]=="approved" and source_key(x)==source_key(item)]
            if len(same)==1 and incoming[source_key(item)]==1:
                match=same[0]
                warnings.append(item["id"]+" replaces earlier record "+rows[match]["id"]+" ("+rows[match]["title"]+"); confirm it is the same development")
        if match is not None and rows[match]["status"]=="retracted":
            raise ValueError("Development was retracted and cannot be republished: "+item["id"])
        if match is None:
            related=[x["id"] for x in rows if source_key(x)==source_key(item)]
            if related: warnings.append(item["id"]+" shares its source and date with "+", ".join(related)+"; confirm it is a different development")
            match=len(rows); rows.append(item)
        else:
            # Editorial fields and the page address survive a pipeline re-export.
            rows[match]={**{k:rows[match][k] for k in EDITORIAL if k in rows[match]},**item}
        claimed.add(match)
    return add_slugs(rows),warnings

def retract(rows,target,reason,today):
    """Keep a minimal tombstone: withdrawn text must not stay in the public file."""
    rows=[{**x,"id":x.get("id") or legacy_id(x)} for x in rows]
    match=next((i for i,x in enumerate(rows) if x["id"]==target),None)
    if match is None: raise ValueError("Unknown development ID: "+target)
    if rows[match]["status"]=="retracted": raise ValueError("Already retracted: "+target)
    kept={k:rows[match][k] for k in ("id","company","segment","published_at","source_url")}
    rows[match]={**kept,"status":"retracted","retracted_at":str(today),"retraction_reason":reason}
    return rows

def write(rows,window=None):
    site=ROOT/"site"; archive=site/"digests"
    dump=lambda path,obj: path.write_text(json.dumps(obj,indent=2)+"\n")
    dump(site/"updates.json",rows)
    archive.mkdir(exist_ok=True)
    windows={(d["week_start"],d["week_end"]) for d in (json.loads(p.read_text()) for p in archive.glob("*.json"))}
    if window: windows.add(window)
    for start,end in sorted(windows):
        found=[x for x in rows if x["status"]=="approved" and start<=x["published_at"]<=end]
        dump(archive/(end+".json"),{"week_start":start,"week_end":end,"findings":found})

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reviewed",type=Path,nargs="?")
    p.add_argument("--confirm-reviewed",action="store_true",required=True)
    p.add_argument("--retract",metavar="ID",help="Withdraw one published development by its ID")
    p.add_argument("--reason",help="Public reason for the retraction")
    args=p.parse_args(argv)
    old=json.loads((ROOT/"site/updates.json").read_text())
    if bool(args.reviewed)==bool(args.retract):
        p.error("Provide either a reviewed digest or --retract ID")
    if args.retract:
        if not (args.reason or "").strip(): p.error("--retract requires --reason")
        try: rows=retract(old,args.retract,args.reason.strip(),date.today())
        except ValueError as exc: p.error(str(exc))
        write(rows)
        print("Retracted; commit through a publication pull request.")
        return
    if args.reason: p.error("--reason applies only to --retract")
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
        try: public.append(public_row(item))
        except ValueError as exc: p.error(str(exc))
    if len({x["id"] for x in public})!=len(public):
        p.error("Development IDs must be unique")
    try: rows,warnings=merge(old,public)
    except ValueError as exc: p.error(str(exc))
    write(rows,(str(start),str(end)))
    for warning in warnings: print("WARNING:",warning)
    print("Approved content exported; commit through a publication pull request.")
if __name__=="__main__":
    main()
