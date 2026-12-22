"""Untrusted scheduler URL handoff; no provider calls or executable inputs."""
import json
from datetime import datetime, timedelta, time
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from .discovery import clean_url, candidate_skip_reason, irrelevant
from .engineering import medium_scope, source_policy

IST = ZoneInfo("Asia/Kolkata")
MAX_BYTES = 128 * 1024
MAX_URLS = 8

def allowed_url(url, vendor, segment, cfg):
    if not isinstance(url,str) or len(url)>2048:
        return None
    try:
        p=urlsplit(url)
        hosts={urlsplit(s["url"]).hostname for s in vendor["sources"] if s["segment"]==segment}
        hosts.update(urlsplit(u).hostname for s,u in cfg.get("alternatives",{}).get(vendor["name"],[]) if s==segment)
        if p.scheme!="https" or p.hostname not in hosts or p.username or p.password or p.port not in (None,443):
            return None
        # The existing collector independently checks exact host and publication.
        norm=clean_url(url)
        if not norm or candidate_skip_reason(norm) or irrelevant(norm) or not medium_scope(norm,source_policy(vendor)):
            return None
        return norm
    except (ValueError,TypeError):
        return None

def load_intake(path,vendors,cfg,start,end,now=None):
    """Wrong-window/malformed envelopes fail closed; individual gaps fall back."""
    now=now or datetime.now(IST)
    expected={(v["name"],s):v for v in vendors for s in v["segments"]}
    empty=lambda reason: ({"status":"unavailable","reason":reason,"expected_segments":len(expected),
                            "accepted_segments":0,"candidate_urls":0}, {})
    if not path: return empty("no_handoff")
    try:
        with Path(path).open("rb") as f:
            raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: return empty("oversized_handoff")
        obj=json.loads(raw)
    except (OSError,ValueError,UnicodeError,RecursionError):
        return empty("missing_or_invalid_handoff")
    if not isinstance(obj,dict) or set(obj)!={"schema_version","week_start","week_end","generated_at","segments"} or type(obj["schema_version"]) is not int or obj["schema_version"]!=1:
        return empty("invalid_schema")
    if obj["week_start"]!=str(start) or obj["week_end"]!=str(end):
        return empty("wrong_reporting_window")
    try:
        made=datetime.fromisoformat(obj["generated_at"].replace("Z","+00:00"))
        earliest=datetime.combine(end+timedelta(days=1),time.min,IST)
        if made.tzinfo is None or not earliest<=made<=now or now-made>timedelta(hours=24):
            return empty("stale_or_future_handoff")
    except (ValueError,TypeError,AttributeError):
        return empty("invalid_generation_time")
    rows=obj["segments"]
    if not isinstance(rows,list) or len(rows)>100:
        return empty("invalid_segments")
    results={}; unknown=0; duplicate=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"company","segment","status","urls"} or not isinstance(row["company"],str) or not isinstance(row["segment"],str):
            unknown+=1;continue
        key=(row["company"],row["segment"])
        if key not in expected:
            unknown+=1;continue
        if key in results:
            duplicate.add(key);continue
        urls=row["urls"]
        if row["status"]!="complete" or not isinstance(urls,list) or not 0<len(urls)<=MAX_URLS:
            results[key]={"reason":"incomplete_or_empty","urls":[]};continue
        safe=[allowed_url(u,expected[key],key[1],cfg) for u in urls]
        if any(u is None for u in safe) or len(set(safe))!=len(safe):
            results[key]={"reason":"invalid_or_duplicate_url","urls":[]};continue
        results[key]={"reason":"validated_candidates","urls":safe}
    for key in duplicate:
        results[key]={"reason":"duplicate_segment","urls":[]}
    for key in expected:
        results.setdefault(key,{"reason":"missing_segment","urls":[]})
    accepted=sum(bool(r["urls"]) for r in results.values())
    return {"status":"available" if accepted else "unavailable","reason":"validated_handoff" if accepted else "no_usable_segments",
            "expected_segments":len(expected),"accepted_segments":accepted,"candidate_urls":sum(len(r["urls"]) for r in results.values()),
            "unknown_or_malformed_rows":unknown,"duplicate_segments":len(duplicate)}, results

def compare(intake,trace,findings):
    """Source URL overlap is a diagnostic, not precision/recall of developments."""
    observed={(e["company"],e["segment"],clean_url(r["source_url"])) for e in trace if e.get("stage")=="evidence" for r in e["records"]}
    qualified={(f["company"],f["segment"],clean_url(f["source_url"])) for f in findings}
    candidates={(company,seg,url) for (company,seg),row in intake.items() for url in row["urls"]}
    def rows(refs):
        return [{"company":c,"segment":s,"url":u} for c,s,u in sorted(refs,key=lambda x:(x[0],x[1],x[2] or ""))]
    return {"scheduler_candidate_urls":len(candidates),"observed_source_overlap":len(candidates&observed),
            "qualified_source_overlap":len(candidates&qualified),"scheduler_only_unassessed":rows(candidates-observed),
            "pipeline_qualified_not_in_scheduler":rows(qualified-candidates),
            "note":"URL overlap only; not independent precision or recall. Scheduler-only candidates need human review."}
