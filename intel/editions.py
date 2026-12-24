"""Weekly editions: one reviewed JSON file per week in site/editions/.

An edition covers all of retail technology. Stories link to a named source and
are labelled official or press. They are not evidence-checked by the research
pipeline; those developments live in site/updates.json and keep their own label.
"""
import json
import re
from datetime import date, timedelta
from urllib.parse import urlsplit

BEATS=("AI shopping","Commerce platforms","Search & personalization","Engineering","Payments","Stores","Fulfilment","Retail media","Security","Deals & policy")
SLUG=re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
STORY={"slug","beat","organization","headline","summary","why_it_matters","published_at","source_name","source_url","source_type"}
LIMITS={"organization":40,"headline":90,"summary":420,"why_it_matters":360,"source_name":60}

def safe_url(url):
    u=urlsplit(url)
    return u.scheme=="https" and bool(u.hostname) and not u.username and not u.password

def text(value,limit,where):
    if not isinstance(value,str) or not value.strip() or value!=value.strip(): raise ValueError(where+": missing or padded text")
    if len(value)>limit: raise ValueError(f"{where}: {len(value)} characters, limit {limit}")
    if re.search(r"[<>]|https?://",value): raise ValueError(where+": plain text only")

def validate(edition,name):
    if set(edition)!={"week_start","week_end","trends","stories"}: raise ValueError(name+": unexpected or missing fields")
    start,end=date.fromisoformat(edition["week_start"]),date.fromisoformat(edition["week_end"])
    if start.weekday() or end-start!=timedelta(days=6) or name!=str(end): raise ValueError(name+": must cover Monday to Sunday and be named after the Sunday")
    for s in edition["stories"]:
        where=name+"/"+str(s.get("slug"))
        if set(s)-{"lead"}!=STORY: raise ValueError(where+": unexpected or missing fields")
        if not SLUG.fullmatch(s["slug"]) or len(s["slug"])>80: raise ValueError(where+": invalid slug")
        if s["beat"] not in BEATS: raise ValueError(where+": unknown beat "+str(s["beat"]))
        if s["source_type"] not in ("official","press"): raise ValueError(where+": source_type must be official or press")
        if s.get("lead",False) not in (True,False): raise ValueError(where+": lead must be true or false")
        if not start<=date.fromisoformat(s["published_at"])<=end: raise ValueError(where+": date outside the week")
        if not safe_url(s["source_url"]): raise ValueError(where+": source must be a plain https link")
        for key,limit in LIMITS.items(): text(s[key],limit,where+"."+key)
    if sum(bool(s.get("lead")) for s in edition["stories"])>1: raise ValueError(name+": choose at most one lead")
    for t in edition["trends"]:
        if set(t)!={"title","take","stories"} or len(t["stories"])<2: raise ValueError(name+": a trend needs a title, a take and at least two stories")
        text(t["title"],80,name+".trend.title");text(t["take"],360,name+".trend.take")
    return edition

def load(folder):
    """Editions, newest first. Any invalid file stops the build."""
    return [validate(json.loads(p.read_text()),p.stem) for p in sorted(folder.glob("*.json"),reverse=True)]
