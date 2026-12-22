"""Private, bounded discovery hints and HTTP-validated parsed-page cache.

History is never evidence. Cached page data is usable only after a fresh
authorized conditional request returns 304 for the exact URL.
"""
import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile
from urllib.parse import urlsplit
from .discovery import clean_url
from .evidence import publication_valid

ROOT=Path(__file__).resolve().parents[1]
VERSION=1
MAX_PAGES=480
MAX_HINTS=2400
MAX_FILE=40_000_000
MAX_AGE=timedelta(days=14)
HINT_AGE=timedelta(days=90)
BASELINES={
  17514942720:"698ffbcb967f7e24407c31008d27b2fa1b67a2bd1bd21d315d9730dfb46aa125",
  17103610993:"f4c15a18acc096b2c67c05f539da81b631e4feb11edbbeaa7ac1f02aab98d814",
  17039376484:"e6fefbdbc2f487299be076c43c6fc17389c15e8ded5ce35bd9fc221a9a1447e6"}

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def parser_version():
    files=("intel/hybrid.py","intel/articles.py","intel/discovery.py","intel/evidence.py","intel/engineering.py","monitor/collector.py","config/research.json","site/vendors.json","intel/history.py")
    return fingerprint([hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files])

def evidence_fingerprint(record):
    return fingerprint({k:record.get(k) for k in ("source_url","published_at","date_quote","date_origin","text","article_verified","article_body_chars")})

def validator(value):
    return value if isinstance(value,str) and 0<len(value)<=512 and not any(ord(c)<32 or ord(c)>126 for c in value) else None

class History:
    def __init__(self,path,today=None):
        self.path=Path(path);self.today=today or date.today();self.version=parser_version()
        self.pages={};self.hints={};self.metrics={k:0 for k in ("history_candidates","history_revalidated","conditional_requests","not_modified","fresh_responses","unchanged_fingerprints","changed_fingerprints","invalidated","cache_misses","load_errors")}
        try:
            if not self.path.exists(): return
            if self.path.stat().st_size>MAX_FILE: raise ValueError("Oversized state")
            data=json.loads(self.path.read_text())
            if data.get("schema")!=VERSION: raise ValueError("State schema")
            self.pages=data["pages"];self.hints=data["hints"]
            if not isinstance(self.pages,dict) or not isinstance(self.hints,dict): raise ValueError("State shape")
            self.prune()
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            self.pages={};self.hints={};self.metrics["load_errors"]+=1

    def recent(self,row,age):
        try: return date.min<=date.fromisoformat(row["seen"])<=self.today and self.today-date.fromisoformat(row["seen"])<=age
        except (ValueError,KeyError,TypeError,AttributeError): return False

    def prune(self):
        self.pages={k:v for k,v in self.pages.items() if isinstance(v,dict) and self.recent(v,MAX_AGE) and v.get("parser")==self.version}
        self.hints={k:v for k,v in self.hints.items() if isinstance(v,dict) and self.recent(v,HINT_AGE)}
        self.pages=dict(sorted(self.pages.items(),key=lambda x:x[1]["seen"],reverse=True)[:MAX_PAGES])
        self.hints=dict(sorted(self.hints.items(),key=lambda x:(x[1]["seen"],bool(x[1].get("qualified"))),reverse=True)[:MAX_HINTS])

    def policy(self,hosts,publications,engineering):
        return fingerprint([self.version,sorted(hosts),sorted(publications or ()),bool(engineering)])

    def lookup(self,url,policy):
        row=self.pages.get(url)
        if (not row or row.get("policy")!=policy or not self.recent(row,MAX_AGE)
                or row.get("parser")!=self.version or not isinstance(row.get("page"),dict)
                or row["page"].get("url")!=url or not isinstance(row["page"].get("text"),str)
                or not isinstance(row["page"].get("links"),list) or not isinstance(row["page"].get("feeds"),list)
                or not isinstance(row["page"].get("evidence",[]),list)
                or any(not isinstance(r,dict) or r.get("source_url")!=url for r in row["page"].get("evidence",[]))
                or row.get("fingerprint")!=fingerprint(row["page"])):
            if row: self.invalidate(url)
            self.metrics["cache_misses"]+=1;return None
        headers={k:v for k,v in (("If-None-Match",validator(row.get("etag"))),("If-Modified-Since",validator(row.get("last_modified")))) if v}
        if not headers: self.metrics["cache_misses"]+=1;return None
        self.metrics["conditional_requests"]+=1
        return row,headers

    def invalidate(self,url):
        if self.pages.pop(url,None) is not None: self.metrics["invalidated"]+=1

    def store(self,url,page,policy,etag=None,last_modified=None):
        # Never cache redirects; exact requested identity only.
        if page.get("url")!=url:
            self.invalidate(url);return
        fresh=fingerprint(page);old=self.pages.get(url)
        if old:
            self.metrics["unchanged_fingerprints" if old.get("fingerprint")==fresh else "changed_fingerprints"]+=1
        self.pages[url]={"page":page,"fingerprint":fresh,"parser":self.version,"policy":policy,
                         "etag":validator(etag),"last_modified":validator(last_modified),"seen":self.today.isoformat()}

    def observe(self,company,segment,records,qualified=()):
        positive={f.get("evidence_id") for f in qualified}
        for r in records:
            if not publication_valid(r): continue
            u=clean_url(r.get("source_url",""))
            if not u or u!=r["source_url"]: continue
            key=fingerprint([company,segment,u,r["published_at"]])
            old=self.hints.get(key,{})
            self.hints[key]={"company":company,"segment":segment,"url":u,"published_at":r["published_at"],
                "fingerprint":evidence_fingerprint(r),"seen":self.today.isoformat(),
                "qualified":r["evidence_id"] in positive or bool(old.get("qualified") and old.get("fingerprint")==evidence_fingerprint(r))}

    def candidates(self,company,segment,start,end,policy,limit=6):
        def eligible(r):
            if r.get("company")!=company or r.get("segment")!=segment or not self.recent(r,HINT_AGE): return False
            u=r.get("url")
            if not isinstance(u,str) or clean_url(u)!=u or not policy(u): return False
            try: d=date.fromisoformat(r["published_at"])
            except (ValueError,TypeError,KeyError): return False
            if start<=d<=end: return True
            # A recurring release-index URL may carry new dated sections.
            # Never revive old individual articles in a new weekly window.
            return bool(r.get("qualified") and start-timedelta(days=35)<=d<start and
                        re.search(r"(?:release-notes|changelog|product-news)/?$",urlsplit(u).path,re.I))
        candidates=[r for r in self.hints.values() if eligible(r)]
        candidates.sort(key=lambda x:(str(start)<=x["published_at"]<=str(end),bool(x.get("qualified")),x["published_at"],x["url"]),reverse=True)
        rows=[];seen=set()
        for r in candidates:
            if r["url"] in seen: continue
            rows.append({"url":r["url"],"label":"Previously observed dated source"});seen.add(r["url"])
            if len(rows)>=limit: break
        self.metrics["history_candidates"]+=len(rows)
        return rows

    def ingest_artifact(self,path,artifact_id):
        path=Path(path)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=BASELINES[artifact_id]: raise ValueError("Baseline hash mismatch")
        with ZipFile(path) as z:
            trace=json.loads(z.read("research-trace.json"));digest=json.loads(z.read("weekly-digest.json"))
        for event in trace:
            if event.get("stage")=="evidence":
                self.observe(event["company"],event["segment"],event["records"],digest["findings"])

    def save(self):
        self.prune()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        data=json.dumps({"schema":VERSION,"pages":self.pages,"hints":self.hints},ensure_ascii=False,separators=(",",":"))
        while len(data.encode())>MAX_FILE and self.pages:
            self.pages.pop(next(reversed(self.pages)));data=json.dumps({"schema":VERSION,"pages":self.pages,"hints":self.hints},ensure_ascii=False,separators=(",",":"))
        tmp=self.path.with_suffix(".tmp");tmp.write_text(data);tmp.replace(self.path)

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);p.add_argument("--seed",action="append",default=[])
    a=p.parse_args();h=History(a.state)
    for seed in a.seed:
        aid,path=seed.split(":",1);h.ingest_artifact(path,int(aid))
    h.save();print("History hints:",len(h.hints))
if __name__=="__main__": main()
