"""Weekly discovery with bounded search, RSS and source-level diagnostics."""
import argparse
import json
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit, urljoin
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
from monitor.collector import Collector, normalize_html
from .llm import settings, complete, request_json
from .research import (ROOT, ANALYZE, VERIFY, RESEARCH, decode, diagnostic,
                       eligible_links, validate_item, select_vendors)
from .report import write_reports
from .structured import analyze_structured
from .discovery import clean_url, rank_links, article_links, article_score, search_prompt, article_key, irrelevant
from .evidence import extract_records, validate_reference, ANALYZE_IDS

class FeedLinks(HTMLParser):
    def __init__(self):
        super().__init__(); self.urls=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="link" and a.get("rel")=="alternate" and a.get("type") in ("application/rss+xml","application/atom+xml"):
            if a.get("href"): self.urls.append(a["href"])

def trusted(url,hosts):
    try:
        p=urlsplit(url)
        return p.scheme=="https" and p.hostname in hosts and not p.username and not p.password and p.port in (None,443)
    except ValueError: return False

def parse_feed(xml,base,hosts):
    if re.search(r"<!DOCTYPE|<!ENTITY",xml,re.I): raise ValueError("Unsafe XML")
    root=ET.fromstring(xml)
    rows=[]
    for item in root.findall(".//item")+root.findall(".//{*}entry"):
        link=item.find("link")
        if link is None: link=item.find("{*}link")
        if link is None: continue
        url=urljoin(base,link.get("href") or link.text or "")
        if not trusted(url,hosts): continue
        title=item.findtext("title") or item.findtext("{*}title") or ""
        rows.append({"url":url,"label":title[:180]})
    return rows[:20]

def retrieve(collector,url,hosts):
    if not trusted(url,hosts): raise PermissionError("Unapproved source host")
    collector._allowed(url)
    with collector._open(url,{"Accept":"text/html, application/rss+xml, application/atom+xml, application/xml, text/xml"}) as response:
        final=response.geturl()
        if not trusted(final,hosts): raise PermissionError("Unapproved final host")
        typ=response.headers.get_content_type()
        # Bounded larger limit for documentation pages; never truncate into evidence silently.
        raw=response.read(8_000_001)
        if len(raw)>8_000_000: raise ValueError("Response exceeds collection limit")
        body=raw.decode(response.headers.get_content_charset() or "utf-8",errors="replace")
    if typ in ("application/rss+xml","application/atom+xml","application/xml","text/xml"):
        return {"url":final,"text":"","links":parse_feed(body,final,hosts),"feeds":[]}
    if typ not in ("text/html","application/xhtml+xml"): raise ValueError("Unsupported content type")
    text=normalize_html(body)
    if len(text)<80: raise ValueError("Insufficient extracted content")
    parser=FeedLinks(); parser.feed(body)
    feeds=[urljoin(final,x) for x in parser.urls if trusted(urljoin(final,x),hosts)]
    return {"url":final,"text":text[:24000],"links":rank_links(article_links(body,final,hosts)+eligible_links(body,final),hosts)[:80],"feeds":feeds[:2],"evidence":extract_records(final,body)}

def search_payload(model,prompt):
    # Minimal documented Responses request. Exact host validation is enforced locally.
    return {"model":model,"input":prompt,"tools":[{"type":"web_search"}],
            "tool_choice":"required","max_output_tokens":1500}

def search_preflight(cfg,usage):
    provider=os.getenv("SEARCH_PROVIDER") or cfg["search_provider"]
    if provider=="none": return {"status":"disabled"}
    try:
        if provider!="openai": raise ValueError("Unsupported search provider")
        key=os.getenv("OPENAI_API_KEY")
        if not key: raise ValueError("Missing search provider key")
        data=request_json("https://api.openai.com/v1/responses",
            search_payload(os.getenv("SEARCH_MODEL") or cfg["search_model"],"Search for the official OpenAI API documentation and cite its URL."),
            {"Authorization":"Bearer "+key},90,usage,"search_preflight")
        if not any(x.get("type")=="web_search_call" and x.get("status")=="completed" for x in data.get("output",[])):
            return {"status":"failed","reason":"No completed search tool call"}
        return {"status":"ok"}
    except Exception as exc:
        return {"status":"failed",**diagnostic(exc,"search_preflight"),**getattr(exc,"safe_detail",{})}

def discover(vendor,start,end,hosts,cfg,usage):
    provider=os.getenv("SEARCH_PROVIDER") or cfg["search_provider"]
    if provider=="none": return []
    if provider!="openai": raise ValueError("Unsupported search provider")
    key=os.getenv("OPENAI_API_KEY")
    if not key: raise ValueError("Missing search provider key")
    if cfg.get("search_preflight",{}).get("status")=="failed": return []
    payload=search_payload(os.getenv("SEARCH_MODEL") or cfg["search_model"],
        search_prompt(vendor,start,end,hosts,cfg.get("fallback_search",False)) + (" Exact feature to find: "+cfg["benchmark_feature"] if cfg.get("benchmark_feature") else ""))
    data=request_json("https://api.openai.com/v1/responses",payload,{"Authorization":"Bearer "+key},90,usage,"search")
    urls=[]
    for o in data.get("output",[]):
        if o.get("type")=="web_search_call":
            for a in o.get("action",{}).get("sources",[]): urls.append(a.get("url",""))
        for c in o.get("content",[]):
            for a in c.get("annotations",[]):
                if a.get("type")=="url_citation": urls.append(a.get("url",""))
    return rank_links([{"url":u,"label":"Search result"} for u in urls],hosts)[:8]

def run_vendor(vendor,start,end,collector,config,cfg,usage,trace,rejected,ask=complete,fetch=retrieve,search=discover):
    sources=[(s["segment"],s["url"],"registry") for s in vendor["sources"]]
    sources += [(seg,url,"alternative") for seg,url in cfg["alternatives"].get(vendor["name"],[])]
    hosts={urlsplit(url).hostname for _,url,_ in sources}
    # Explicitly permit only independently configured hostnames; search hits are not trusted by default.
    health=[]; findings=[]; errors=[]; cache={}; article_cache={}
    def get(url,kind):
        url=clean_url(url)
        if not url: return None
        if url in cache: return cache[url]
        if kind in ("followup","article_fallback") and irrelevant(url): return None
        key=article_key(url)
        if kind in ("followup","article_fallback") and key in article_cache: return article_cache[key]
        try:
            page=fetch(collector,url,hosts)
            cache[url]=page
            if kind in ("followup","article_fallback"): article_cache[key]=page
            health.append({"company":vendor["name"],"url":url,"kind":kind,"status":"accessible","text_chars":len(page["text"]),"extracted_dates":sorted({r["published_at"] for r in page.get("evidence",[])}),"in_window_dates":sorted({r["published_at"] for r in page.get("evidence",[]) if str(start)<=r["published_at"]<=str(end)}),"date_origins":sorted({r["date_origin"] for r in page.get("evidence",[])})})
            return page
        except Exception as exc:
            detail={"company":vendor["name"],"url":url,"kind":kind,"status":"error",**diagnostic(exc,"source_fetch")}
            health.append(detail); errors.append(detail); cache[url]=None
            return None
    def call(system,prompt):
        return decode(ask(system,json.dumps(prompt),config))
    try:
        hits=search(vendor["name"],start,end,hosts,cfg,usage)
        trace.append({"company":vendor["name"],"stage":"web_search","urls":[x["url"] for x in hits]})
    except Exception as exc:
        hits=[]; errors.append({"company":vendor["name"],**diagnostic(exc,"web_search"),**getattr(exc,"safe_detail",{})})
    fallback_used=False
    def fallback():
        nonlocal fallback_used
        if fallback_used or cfg.get("max_search_calls_per_vendor",2)<2 or cfg.get("search_preflight",{}).get("status")!="ok": return []
        fallback_used=True
        try:
            more=search(vendor["name"],start,end,hosts,{**cfg,"fallback_search":True},usage)
            trace.append({"company":vendor["name"],"stage":"fallback_search","urls":[x["url"] for x in more]})
            return more
        except Exception as exc:
            errors.append({"company":vendor["name"],**diagnostic(exc,"fallback_search"),**getattr(exc,"safe_detail",{})})
            return []
    if not any(article_score(x["url"],x["label"])>0 for x in hits):
        hits=rank_links(hits+fallback(),hosts)
    for seg in vendor["segments"]:
        pages=[]; links=list(hits)
        for segment,url,kind in sources:
            if segment!=seg: continue
            page=get(url,kind)
            if not page: continue
            if page["text"]: pages.append(page)
            links.extend(page["links"])
            for feed in page["feeds"]:
                fp=get(feed,"rss")
                if fp: links.extend(fp["links"])
        links=rank_links(links,hosts)[:100]
        try:
            if links:
                plan=call(RESEARCH,{"vendor":vendor["name"],"start":str(start),"end":str(end),"links":links})
                ids=plan.get("followups",[]) if isinstance(plan,dict) else []
                if not isinstance(ids,list): ids=[]
                selected=list(dict.fromkeys(i for i in ids if type(i) is int and 0<=i<len(links)))[:cfg["max_pages_per_source"]]
                # Search hits are independent fallback candidates even when planner chooses none.
                chosen=rank_links(hits+[links[i] for i in selected]+links[:4],hosts)
                for entry in chosen[:8]:
                    page=get(entry["url"],"followup")
                    if page and page["text"]: pages.append(page)
                trace.append({"company":vendor["name"],"segment":seg,"stage":"planning","selected":[links[i]["url"] for i in selected]})
            pages=list({x["url"]:x for x in pages}.values())[:12]
            def has_dated(p):
                return any(str(start)<=r["published_at"]<=str(end) for r in p.get("evidence",[]))
            if not any(has_dated(p) for p in pages):
                more=fallback()
                for entry in rank_links(more+[x for p in pages for x in p.get("links",[])],hosts):
                    if entry["url"] in cache or article_score(entry["url"],entry["label"])<=0: continue
                    if len(cache)>=16: break
                    page=get(entry["url"],"article_fallback")
                    if page and page["text"]: pages.append(page)
                    if any(has_dated(p) for p in pages): break
            if not pages: continue
            records=list({r["evidence_id"]:r for p in pages for r in p.get("evidence",[])
                          if str(start)<=r["published_at"]<=str(end)}.values())[:50]
            trace.append({"company":vendor["name"],"segment":seg,"stage":"evidence","records":records})
            if not records: continue
            schema_log=[]
            raw=analyze_structured({"company":vendor["name"],"segment":seg,"start":str(start),"end":str(end),"evidence":records},records,start,end,config,ask,schema_log)
            for event in schema_log:
                trace.append({"company":vendor["name"],"segment":seg,**event})
                for reason in event["issues"]:
                    rejected.append({"company":vendor["name"],"segment":seg,"reason":reason,"attempt":event["attempt"]})
            if not isinstance(raw,list): raise ValueError("Expected findings array")
            for item in raw[:10]:
                checked,reason=validate_reference(item,records,start,end)
                if not checked:
                    rejected.append({"company":vendor["name"],"segment":seg,"reason":reason})
                    continue
                record=next(r for r in records if r["evidence_id"]==checked["evidence_id"])
                verdict=call(VERIFY,{"company":vendor["name"],"finding":checked,"source_text":record["text"],
                                     "publication_date_evidence":record["date_quote"],"date_origin":record["date_origin"]})
                if isinstance(verdict,dict) and verdict.get("accept") is True:
                    findings.append({**checked,"company":vendor["name"],"segment":seg,"verification":"model_reviewed_requires_human_review"})
                else: rejected.append({"company":vendor["name"],"title":checked["title"],"reason":"model evidence review rejected"})
            trace.append({"company":vendor["name"],"segment":seg,"stage":"analysis","pages":[p["url"] for p in pages],"proposed":len(raw)})
        except Exception as exc:
            errors.append({"company":vendor["name"],"segment":seg,**diagnostic(exc,"analysis"),**getattr(exc,"safe_detail",{})})
    return findings,health,errors

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--company",action="append")
    p.add_argument("--end",type=date.fromisoformat,default=datetime.now(ZoneInfo("Asia/Kolkata")).date()-timedelta(days=1))
    args=p.parse_args(); start=args.end-timedelta(days=6)
    cfg=json.loads((ROOT/"config/research.json").read_text())
    config=settings(); usage=[]; config["usage_log"]=usage
    vendors=select_vendors(json.loads((ROOT/"site/vendors.json").read_text()),args.company)
    findings=[]; health=[]; errors=[]; trace=[]; rejected=[]
    collector=Collector(timeout=15)
    cfg["search_preflight"]=search_preflight(cfg,usage)
    print("Search preflight:",json.dumps(cfg["search_preflight"]),flush=True)
    if cfg["search_preflight"]["status"]=="failed":
        errors.append({"stage":"search_preflight",**cfg["search_preflight"]})
    for vendor in vendors:
        f,h,e=run_vendor(vendor,start,args.end,collector,config,cfg,usage,trace,rejected)
        findings.extend(f); health.extend(h); errors.extend(e)
        print(vendor["name"],len(f),"findings",len(e),"errors",flush=True)
    unique={}
    for f in findings:
        key=(f["company"],f["published_at"],re.sub(r"[^a-z0-9]","",f["title"].lower()))
        unique.setdefault(key,f)
    findings=list(unique.values())
    state="partial" if errors else "complete"
    if not any(h["status"]=="accessible" for h in health): state="failed"
    report={"week_start":str(start),"week_end":str(args.end),"status":"draft","execution_status":state,
            "provider":config["provider"],"model":config["model"],"companies_attempted":[v["name"] for v in vendors],
            "coverage":health,"findings":findings,"errors":errors,"search_preflight":cfg["search_preflight"],
            "notice":"Model-reviewed drafts; verify original sources before publishing. No findings does not establish no releases."}
    out=ROOT/"private_data"; out.mkdir(exist_ok=True)
    for name,obj in {"weekly-digest":report,"source-health":health,"research-trace":trace,"rejected-findings":rejected,
                     "llm-usage":usage,"search-preflight":cfg["search_preflight"],"execution-summary":{"status":state,"companies":len(vendors),"findings":len(findings),"errors":len(errors)}}.items():
        (out/(name+".json")).write_text(json.dumps(obj,indent=2)+"\n")
    write_reports(report,out)
    if state=="partial": print("::warning::Partial research coverage; inspect source-health and digest artifacts.")
    return 1 if state=="failed" else 0

if __name__=="__main__": raise SystemExit(main())
