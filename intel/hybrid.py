"""Weekly discovery with bounded search, RSS and source-level diagnostics."""
import argparse
import json
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit, urljoin
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
from monitor.collector import Collector, normalize_html
from .llm import settings, complete, request_json
from .budget import Budget, load_policy, tokens as provider_tokens
from .scheduler_intake import load_intake, compare as compare_scheduler
from .research import (ROOT, ANALYZE, VERIFY, RESEARCH, decode, diagnostic,
                       eligible_links, validate_item, select_vendors)
from .report import write_reports
from .qualification import qualify, consolidate_sources, quality_metrics
from .structured import analyze_structured
from .reviewer import review_finding
from .facts import research_facts,claim_metrics
from .engineering import ENGINEERING_SEGMENTS, source_policy, medium_scope, engineering_relevant
from .discovery import clean_url, rank_links, article_links, article_score, search_prompt, article_key, irrelevant, window_rank, discovery_prompt, candidate_skip_reason, release_index_evidence, index_children
from .evidence import extract_records, validate_reference, ANALYZE_IDS
from .articles import article_records, feed_date, prioritize_feed, engineering_record_valid, listing_url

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
        links=list(item.findall("link"))+list(item.findall("{*}link"))
        link=next((x for x in links if x.get("rel","alternate")=="alternate" and (x.get("href") or x.text)),None)
        if link is None: continue
        url=urljoin(base,link.get("href") or link.text or "")
        if not trusted(url,hosts): continue
        title=item.findtext("title") or item.findtext("{*}title") or ""
        raw=item.findtext("pubDate") or item.findtext("{*}published") or ""
        row={"url":url,"label":title[:180]}
        d=feed_date(raw)
        if d: row.update({"published_at":d,"feed_date_quote":raw[:120],"feed_date_origin":"rss_pubDate" if item.find("pubDate") is not None else "atom_published","feed_url":base})
        rows.append(row)
    return rows[:100]

def retrieve(collector,url,hosts,publications=None,engineering=False,history=None):
    policy=lambda u: trusted(u,hosts) and medium_scope(u,publications)
    if not policy(url): raise PermissionError("Unapproved source publication")
    if not trusted(url,hosts): raise PermissionError("Unapproved source host")
    collector._allowed(url)
    headers={"Accept":"text/html, application/rss+xml, application/atom+xml, application/xml, text/xml"}
    signature=history.policy(hosts,publications,engineering) if history else None
    cached=history.lookup(url,signature) if history else None
    if cached: headers.update(cached[1])
    try:
        with collector._open(url,headers,url_policy=policy) as response:
            final=response.geturl()
            if not policy(final): raise PermissionError("Unapproved final source")
            typ=response.headers.get_content_type()
            if typ not in ("text/html","application/xhtml+xml","application/rss+xml","application/atom+xml","application/xml","text/xml"):
                raise ValueError("Unsupported content type")
            raw=response.read(8_000_001)
            if len(raw)>8_000_000: raise ValueError("Response exceeds collection limit")
            body=raw.decode(response.headers.get_content_charset() or "utf-8",errors="replace")
            etag=response.headers.get("ETag");modified=response.headers.get("Last-Modified")
    except HTTPError as exc:
        if exc.code==304 and cached and exc.geturl()==url and policy(url):
            history.metrics["not_modified"]+=1
            history.store(url,cached[0]["page"],signature,cached[0].get("etag"),cached[0].get("last_modified"))
            return cached[0]["page"]
        if history: history.invalidate(url)
        raise
    if history: history.metrics["fresh_responses"]+=1
    def persist(page):
        if history: history.store(url,page,signature,etag,modified)
        return page
    if typ in ("application/rss+xml","application/atom+xml","application/xml","text/xml"):
        links=[x for x in parse_feed(body,final,hosts) if policy(x["url"])]
        return persist({"url":final,"text":"","links":links,"feeds":[],"ingestion":"xml_feed"})
    if typ not in ("text/html","application/xhtml+xml"): raise ValueError("Unsupported content type")
    text=normalize_html(body)
    if len(text)<80: raise ValueError("Insufficient extracted content")
    parser=FeedLinks(); parser.feed(body)
    feeds=[urljoin(final,x) for x in parser.urls if policy(urljoin(final,x))]
    records,article_diag=article_records(final,body) if engineering else (extract_records(final,body),{})
    return persist({"url":final,"text":text[:24000],"links":[x for x in rank_links(article_links(body,final,hosts)+eligible_links(body,final),hosts) if policy(x["url"])][:80],"feeds":feeds[:2],"evidence":records,"ingestion":"html","article_diagnostics":article_diag})

def search_payload(model,prompt,context_size=None):
    # Minimal documented Responses request. Exact host validation is enforced locally.
    return {"model":model,"input":prompt,"tools":[{"type":"web_search",**({"search_context_size":context_size} if context_size else {})}],
            "tool_choice":"required","max_output_tokens":1500}

def search_preflight(cfg,usage):
    return {"status":"deferred","reason":"provider_validated_on_first_real_search"}

def discover(vendor,start,end,hosts,cfg,usage):
    provider=os.getenv("SEARCH_PROVIDER") or cfg["search_provider"]
    if provider=="none": return []
    if provider!="openai": raise ValueError("Unsupported search provider")
    key=os.getenv("OPENAI_API_KEY")
    if not key: raise ValueError("Missing search provider key")
    if cfg.get("search_preflight",{}).get("status")=="failed": return []
    scope=cfg.get("publication_scopes",[])
    search_sites=hosts-{"medium.com"}
    extra=(" Engineering implementations: AI/ML, search, recommendation, catalog, experimentation and commerce architecture. Exclude recruiting and unrelated corporate posts." if cfg.get("engineering") else "")
    if scope: extra+=" Also search only these Medium publication paths: "+", ".join("site:medium.com/"+p for p in scope)+". Do not use other Medium pages."
    payload=search_payload(os.getenv("SEARCH_MODEL") or cfg["search_model"],
        discovery_prompt(vendor,start,end,search_sites,cfg.get("benchmark_feature"),cfg.get("fallback_search",False),cfg.get("engineering",False)) + extra, cfg.get("search_context_size"))
    budget=cfg.get("budget")
    if budget: payload["max_tool_calls"]=budget.policy["max_web_tool_calls_per_request"]
    data=request_json("https://api.openai.com/v1/responses",payload,{"Authorization":"Bearer "+key},90,usage,"search",budget=budget,provider="openai",vendor=vendor)
    urls=[]
    for o in data.get("output",[]):
        if o.get("type")=="web_search_call":
            for a in o.get("action",{}).get("sources",[]): urls.append(a.get("url",""))
        for c in o.get("content",[]):
            for a in c.get("annotations",[]):
                if a.get("type")=="url_citation": urls.append(a.get("url",""))
    return window_rank([{"url":u,"label":"Search result"} for u in urls],hosts,start,end,cfg.get("benchmark_feature"))[:12]

def run_vendor(vendor,start,end,collector,config,cfg,usage,trace,rejected,ask=complete,fetch=retrieve,search=discover,history=None):
    config={**config,"vendor":vendor["name"]}
    cfg={**cfg,"budget":config.get("budget")}
    sources=[(s["segment"],s["url"],"explicit_feed" if s.get("kind") in ("rss","atom") else "registry") for s in vendor["sources"]]
    publications=source_policy(vendor)
    engineering=vendor.get("source_type")=="engineering"
    sources += [(seg,url,"alternative") for seg,url in cfg["alternatives"].get(vendor["name"],[])]
    hosts={urlsplit(url).hostname for _,url,_ in sources}
    # Explicitly permit only independently configured hostnames; search hits are not trusted by default.
    health=[]; findings=[]; errors=[]; cache={}; article_cache={}
    usage_start=len(usage); search_calls=0; planning_calls=0; cache_hits=0; skipped={}
    def candidate_allowed(url,kind):
        reason=candidate_skip_reason(url)
        if reason and kind not in ("registry","alternative","explicit_feed"):
            if url not in skipped:
                skipped[url]=reason
                trace.append({"company":vendor["name"],"stage":"candidate_skipped","url":url,"reason":reason,"kind":kind})
            return False
        return True
    def ranked(rows):
        return window_rank([x for x in rows if trusted(clean_url(x.get("url","")) or "",hosts) and candidate_allowed(clean_url(x.get("url","")) or "", "discovered")],hosts,start,end,cfg.get("benchmark_feature"))
    def search_once(options):
        nonlocal search_calls
        if cfg.get("stage")=="discovery": return []
        if search_calls>=max(0,int(cfg.get("max_search_calls_per_vendor",2))): return []
        search_calls+=1
        return search(vendor["name"],start,end,hosts,options,usage)
    def finish():
        trace.append({"company":vendor["name"],"stage":"discovery_metrics","issues":[],"search_calls":search_calls,"planning_calls":planning_calls,"retrieval_attempts":len(health),"accessible_sources":sum(x["status"]=="accessible" for x in health),"source_errors":len(errors),"skipped_candidates":len(skipped),"retrieval_cache_hits":cache_hits,"usage_entries":len(usage)-usage_start,"tokens":sum((x.get("usage") or {}).get("total_tokens") or ((x.get("usage") or {}).get("input_tokens",0) or 0)+((x.get("usage") or {}).get("output_tokens",0) or 0) for x in usage[usage_start:])})
        return findings,health,errors
    def get(url,kind):
        nonlocal cache_hits
        url=clean_url(url)
        if not url or not trusted(url,hosts) or not medium_scope(url,publications): return None
        if not candidate_allowed(url,kind): return None
        if url in cache:
            cache_hits+=1
            return cache[url]
        if kind in ("followup","article_fallback","index_followup") and irrelevant(url): return None
        key=article_key(url)
        if kind in ("followup","article_fallback","index_followup") and key in article_cache:
            cache_hits+=1
            return article_cache[key]
        try:
            page=fetch(collector,url,hosts,publications=publications,engineering=engineering,history=history) if fetch is retrieve else fetch(collector,url,hosts)
            if not trusted(page["url"],hosts) or not medium_scope(page["url"],publications): raise PermissionError("Unapproved final source")
            if kind=="explicit_feed" and page.get("ingestion")!="xml_feed": raise ValueError("Configured feed did not return XML")
            cache[url]=page
            if kind in ("followup","article_fallback","index_followup"): article_cache[key]=page
            health.append({"company":vendor["name"],"url":url,"kind":kind,"status":"accessible","ingestion":page.get("ingestion","unknown"),"text_chars":len(page["text"]),"extracted_dates":sorted({r["published_at"] for r in page.get("evidence",[])}),"in_window_dates":sorted({r["published_at"] for r in page.get("evidence",[]) if str(start)<=r["published_at"]<=str(end)}),"date_origins":sorted({r["date_origin"] for r in page.get("evidence",[])}),"article_diagnostics":page.get("article_diagnostics",{}),"feed_entries":len(page.get("links",[])) if page.get("ingestion")=="xml_feed" else None})
            return page
        except Exception as exc:
            detail={"company":vendor["name"],"url":url,"kind":kind,"status":"error",**diagnostic(exc,"source_fetch")}
            if history: history.invalidate(url)
            health.append(detail); errors.append(detail); cache[url]=None
            return None
    def scheduler_urls(seg):
        row=cfg.get("scheduler_intake",{}).get((vendor["name"],seg),{"reason":"no_handoff","urls":[]})
        return row["urls"],row["reason"]
    preferred=cfg.get("scheduler_mode")=="preferred" and not cfg.get("benchmark_feature") and cfg.get("stage")!="discovery"
    def route(seg,decision,reason,urls=()):
        trace.append({"company":vendor["name"],"segment":seg,"stage":"scheduler_route","decision":decision,"reason":reason,"candidate_count":len(urls)})
    def call(system,prompt):
        return decode(ask(system,json.dumps(prompt),config))
    if engineering:
        # Separate engineering path: dated feeds first, then official HTML,
        # then bounded web search only when usable article evidence is absent.
        for seg in vendor["segments"]:
            pages=[]; feed_rows=[]; html_links=[]; attempted={}; known_dated=set()
            def allowed_rows(rows):
                return [x for x in rows if trusted(x.get("url",""),hosts) and medium_scope(x["url"],publications) and candidate_allowed(clean_url(x["url"]) or "", "discovered")]
            def candidates(rows,kind,limit):
                added=0
                for entry in rows:
                    if added>=limit or len(attempted)>=24: break
                    if listing_url(entry["url"]): continue
                    key=article_key(entry["url"])
                    if entry.get("published_at") and str(start)<=entry["published_at"]<=str(end): known_dated.add(key)
                    if key in attempted: continue
                    added+=1
                    attempted[key]="retrieval_failed"
                    page=get(entry["url"],kind)
                    if not page or not page.get("text"): continue
                    attempted[key]="parse_failed"
                    # Feed date mismatch is diagnostic and fails closed for
                    # that candidate. Never copy feed date into article evidence.
                    records=[r for r in page.get("evidence",[]) if engineering_record_valid(r)]
                    hint=entry.get("published_at")
                    if hint and records and any(r["published_at"]!=hint for r in records):
                        trace.append({"company":vendor["name"],"segment":seg,"stage":"article_date_conflict","url":entry["url"],"feed_date":hint,"article_dates":[r["published_at"] for r in records]})
                        attempted[key]="date_conflict"
                        continue
                    if records:
                        attempted[key]="parsed"
                        pages.append({**page,"evidence":records})
            def usable():
                return any(str(start)<=r["published_at"]<=str(end) and engineering_relevant(r["text"]) for p in pages for r in p.get("evidence",[]))
            try:
                for segment,url,kind in sources:
                    if segment==seg and kind=="explicit_feed":
                        fp=get(url,kind)
                        if fp: feed_rows.extend(allowed_rows(fp["links"]))
                prioritized=prioritize_feed(feed_rows,start,end)
                trace.append({"company":vendor["name"],"segment":seg,"stage":"feed_discovery","entries":len(feed_rows),"prioritized":prioritized[:20]})
                candidates(prioritized,"followup",8)
                if history:
                    hints=history.candidates(vendor["name"],seg,start,end,lambda u: trusted(u,hosts) and medium_scope(u,publications))
                    candidates(hints,"history_followup",6)
                    history.metrics["history_revalidated"]+=sum(article_key(x["url"]) in attempted and attempted[article_key(x["url"])]=="parsed" for x in hints)
                if not usable():
                    for segment,url,kind in sources:
                        if segment!=seg or kind=="explicit_feed": continue
                        page=get(url,kind)
                        if not page: continue
                        html_links.extend(allowed_rows(page["links"]))
                        for feed in page["feeds"]:
                            fp=get(feed,"rss")
                            if fp: feed_rows.extend(allowed_rows(fp["links"]))
                    candidates(prioritize_feed(feed_rows,start,end),"followup",8)
                    if not usable():
                        local=rank_links(html_links,hosts)
                        local.sort(key=lambda r: engineering_relevant(r["label"]+" "+urlsplit(r["url"]).path.replace("-"," ").replace("_"," ")),reverse=True)
                        candidates(local,"followup",8)
                # Try scheduler URLs only at the original web-search boundary.
                # Failed/partial scheduler attempts must not hide existing fallback.
                urls,reason=scheduler_urls(seg)
                scheduler_attempted=bool(preferred and not usable() and urls)
                scheduler_ok=False
                if scheduler_attempted:
                    original_pages=list(pages); original_attempted=dict(attempted)
                    candidates(allowed_rows([{"url":u,"label":"Scheduler candidate"} for u in urls]),"scheduler_candidate",8)
                    scheduler_ok=not errors and all(attempted.get(article_key(u))=="parsed" and any(
                        article_key(p["url"])==article_key(u) and any(str(start)<=r["published_at"]<=str(end) and engineering_relevant(r["text"]) for r in p.get("evidence",[]))
                        for p in pages) for u in urls) and usable()
                    if not scheduler_ok:
                        pages[:]=original_pages
                        attempted.clear(); attempted.update(original_attempted)
                    route(seg,"scheduler" if scheduler_ok else "fallback","verified_dated_article_evidence" if scheduler_ok else "candidate_validation_failed",urls)
                else:
                    route(seg,"existing",reason if preferred else cfg.get("scheduler_mode","off"),urls)
                # Searching for the same known URLs cannot repair parsing.
                known_parse_failure=bool(known_dated) and all(attempted.get(k) in ("parse_failed","date_conflict") for k in known_dated)
                if not usable() and not known_parse_failure:
                    try:
                        hits=search_once({**cfg,"engineering":True,"publication_scopes":sorted(publications)})
                        hits=allowed_rows(hits)
                        trace.append({"company":vendor["name"],"segment":seg,"stage":"web_search","urls":[x["url"] for x in hits]})
                        candidates(hits,"article_fallback",8)
                    except Exception as exc:
                        errors.append({"company":vendor["name"],"segment":seg,**diagnostic(exc,"web_search"),**getattr(exc,"safe_detail",{})})
                else:
                    trace.append({"company":vendor["name"],"segment":seg,"stage":"web_search_skipped","reason":"known_dated_candidates_failed_parsing" if known_parse_failure else "usable_article_evidence"})
                records=list({r["evidence_id"]:r for p in pages for r in p.get("evidence",[]) if str(start)<=r["published_at"]<=str(end) and engineering_record_valid(r) and engineering_relevant(r["text"])}.values())[:30]
                failed=sum(v!="parsed" for v in attempted.values())
                coverage_status="partial" if (failed or errors) and records else "evidence_unavailable" if (failed or errors) and not records else "verified_evidence" if records else "no_qualifying_evidence"
                trace.append({"company":vendor["name"],"segment":seg,"stage":"evidence_coverage","status":coverage_status,"attempted_articles":len(attempted),"parsed_articles":sum(v=="parsed" for v in attempted.values()),"failed_articles":failed,"qualifying_records":len(records),"known_dated_candidates":len(known_dated),"outcomes":[{"url_key":list(k),"status":v} for k,v in attempted.items()]})
                trace.append({"company":vendor["name"],"segment":seg,"stage":"evidence","records":records})
                if not records or cfg.get("stage")=="discovery": continue
                verified,events=research_facts(vendor["name"],seg,records,start,end,config,ask)
                findings.extend(verified)
                for event in events:
                    trace.append({"company":vendor["name"],"segment":seg,**event})
                    if event["issues"]: rejected.append({"company":vendor["name"],"segment":seg,**event})
            except Exception as exc:
                errors.append({"company":vendor["name"],"segment":seg,**diagnostic(exc,"analysis"),**getattr(exc,"safe_detail",{})})
        return finish()
    # Collect explicitly configured sources first. Their records do not replace
    # primary search, but can prove a second search redundant.
    official={}
    for seg in vendor["segments"]:
        pages=[]; links=[]
        for segment,url,kind in sources:
            if segment!=seg: continue
            page=get(url,kind)
            if not page: continue
            if page["text"]: pages.append(page)
            links.extend(page["links"])
            for feed in page["feeds"]:
                fp=get(feed,"rss")
                if fp: links.extend(fp["links"])
        if history:
            hints=history.candidates(vendor["name"],seg,start,end,lambda u:trusted(u,hosts) and medium_scope(u,publications))
            for entry in hints:
                page=get(entry["url"],"history_followup")
                if page and page["text"]:
                    pages.append(page)
                    history.metrics["history_revalidated"]+=int(any(str(start)<=r["published_at"]<=str(end) for r in page.get("evidence",[])))
            if hints: trace.append({"company":vendor["name"],"segment":seg,"stage":"history_discovery","urls":[x["url"] for x in hints]})
        if cfg.get("deterministic_first"):
            for entry in ranked(links)[:8]:
                # Prefetch deterministically, but preserve the prior candidate
                # ordering and evidence cap when independent search is needed.
                get(entry["url"],"followup")
        official[seg]=(pages,links)
    scheduler_pages={}
    scheduler_reason="no_handoff"
    if preferred:
        for seg in vendor["segments"]:
            urls,scheduler_reason=scheduler_urls(seg)
            if not urls: break
            validated=[]
            for url in urls:
                page=get(url,"scheduler_candidate")
                if not page or not page.get("text") or not any(str(start)<=r["published_at"]<=str(end) for r in page.get("evidence",[])):
                    scheduler_reason="candidate_validation_failed"; break
                validated.append(page)
            if len(validated)!=len(urls): break
            scheduler_pages[seg]=validated
    use_scheduler=preferred and len(scheduler_pages)==len(vendor["segments"]) and not errors
    for seg in vendor["segments"]:
        urls,reason=scheduler_urls(seg)
        route(seg,"scheduler" if use_scheduler else "fallback" if preferred else "existing",
              "verified_dated_source_candidates" if use_scheduler else (scheduler_reason if not errors else "source_errors") if preferred else cfg.get("scheduler_mode","off"),urls)
        if use_scheduler:
            official[seg][0].extend(scheduler_pages[seg])
    primary_failed=False
    # Only an explicitly configured, dated product release index can replace
    # primary search, and only when every segment has that coverage and no
    # source failed. Ordinary dated articles do not establish completeness.
    authoritative=bool(cfg.get("deterministic_first") and not errors and not cfg.get("benchmark_feature") and all(
        release_index_evidence(official[seg][0],[r for r in cfg.get("release_index_profiles",{}).get(vendor["name"],[]) if r["segment"]==seg],start,end)
        for seg in vendor["segments"]) and all(any(clean_url(url)==clean_url(r["url"]) and r["segment"]==seg for r in cfg.get("release_index_profiles",{}).get(vendor["name"],[])) for seg,url,_ in sources))
    try:
        hits=[] if authoritative or use_scheduler else search_once({**cfg,"engineering":engineering,"publication_scopes":sorted(publications)})
        trace.append({"company":vendor["name"],"stage":"web_search_skipped" if authoritative or use_scheduler else "web_search","reason":"scheduler_verified_candidates" if use_scheduler else "verified_product_release_index" if authoritative else "coverage_gap","urls":[x["url"] for x in hits]})
    except Exception as exc:
        primary_failed=True
        hits=[]; errors.append({"company":vendor["name"],**diagnostic(exc,"web_search"),**getattr(exc,"safe_detail",{})})
    hits=[x for x in hits if trusted(x["url"],hosts) and medium_scope(x["url"],publications)]
    fallback_used=False; fallback_hits=[]
    def fallback():
        nonlocal fallback_used,fallback_hits
        if fallback_used: return fallback_hits
        if cfg.get("max_search_calls_per_vendor",2)<2 or cfg.get("search_preflight",{}).get("status")=="failed": return []
        fallback_used=True
        try:
            more=search_once({**cfg,"fallback_search":True,"engineering":engineering,"publication_scopes":sorted(publications)})
            trace.append({"company":vendor["name"],"stage":"fallback_search","urls":[x["url"] for x in more]})
            fallback_hits=[x for x in more if trusted(x["url"],hosts) and medium_scope(x["url"],publications)]
            return fallback_hits
        except Exception as exc:
            errors.append({"company":vendor["name"],**diagnostic(exc,"fallback_search"),**getattr(exc,"safe_detail",{})})
            return []
    weak_initial=not any(article_score(x["url"],x.get("label",""))>0 for x in hits)
    for seg in vendor["segments"]:
        pages,local_links=official[seg]
        rules=[r for r in cfg.get("release_index_profiles",{}).get(vendor["name"],[]) if r["segment"]==seg]
        authority=[] if cfg.get("benchmark_feature") or primary_failed or errors else release_index_evidence(pages,rules,start,end)
        if use_scheduler:
            trace.append({"company":vendor["name"],"segment":seg,"stage":"fallback_search_skipped","reason":"scheduler_verified_candidates"})
        elif weak_initial and authority:
            trace.append({"company":vendor["name"],"segment":seg,"stage":"fallback_search_skipped","reason":"verified_product_release_index","evidence_ids":authority})
        elif weak_initial:
            # Preserve the existing fallback budget for vendors without verified
            # scoped coverage; do not infer completeness from a listing date.
            fallback()
        segment_hits=ranked(hits+fallback_hits)
        links=segment_hits+local_links
        links=[x for x in ranked(links) if medium_scope(x["url"],publications)][:100]
        try:
            if links:
                plan={}
                if cfg.get("stage")!="discovery" and planning_calls<max(0,int(cfg.get("max_planning_calls_per_vendor",1))):
                    planning_calls+=1
                    try:
                        plan=call(RESEARCH,{"vendor":vendor["name"],"start":str(start),"end":str(end),"links":links[:30]})
                    except Exception as exc:
                        errors.append({"company":vendor["name"],"segment":seg,**diagnostic(exc,"planning"),**getattr(exc,"safe_detail",{})})
                ids=plan.get("followups",[]) if isinstance(plan,dict) else []
                if not isinstance(ids,list): ids=[]
                selected=list(dict.fromkeys(i for i in ids if type(i) is int and 0<=i<min(len(links),30)))[:max(0,int(cfg.get("max_pages_per_source",4)))]
                # Search hits are independent fallback candidates even when planner chooses none.
                chosen=ranked(segment_hits+[links[i] for i in selected]+links[:8])
                for entry in chosen[:8]:
                    page=get(entry["url"],"followup")
                    if page and page["text"]: pages.append(page)
                trace.append({"company":vendor["name"],"segment":seg,"stage":"planning","selected":[links[i]["url"] for i in selected]})
            # A dated listing is not proof all dated announcements were seen.
            # Reserve a bounded direct-child pass for configured official news
            # indexes without displacing independent search results.
            index_urls=cfg.get("news_index_sources",{}).get(vendor["name"],[])
            index_candidates=[]
            for page in official[seg][0]:
                if page["url"] in index_urls:
                    index_candidates.extend(index_children(page["url"],page["links"],hosts,start,end))
            index_selected=[]
            for entry in list({x["url"]:x for x in index_candidates}.values())[:4]:
                if entry["url"] in cache and cache[entry["url"]] is None: continue
                page=get(entry["url"],"index_followup")
                index_selected.append(entry["url"])
                if page and page["text"]: pages.append(page)
            if index_selected:
                trace.append({"company":vendor["name"],"segment":seg,"stage":"news_index_followup","urls":index_selected})
            pages=list({x["url"]:x for x in pages}.values())
            def has_dated(p):
                return any(str(start)<=r["published_at"]<=str(end) for r in p.get("evidence",[]))
            if not any(has_dated(p) for p in pages):
                more=fallback()
                fallback_candidates=ranked(more+[x for p in pages for x in p.get("links",[])])
                fallback_count=0
                for entry in fallback_candidates:
                    if entry["url"] in cache:
                        cached=cache[entry["url"]]
                        if cached and cached.get("text") and all(p["url"]!=cached["url"] for p in pages): pages.append(cached)
                        continue
                    if fallback_count>=max(0,int(cfg.get("max_fallback_candidates",8))): break
                    fallback_count+=1
                    page=get(entry["url"],"article_fallback")
                    if page and page["text"]: pages.append(page)
                    # A dated unrelated page must not starve other candidates.
            records=list({r["evidence_id"]:r for p in pages for r in p.get("evidence",[])
                          if str(start)<=r["published_at"]<=str(end)}.values())[:50]
            # Vendor-level failures conservatively mark all its segments partial.
            trace.append({"company":vendor["name"],"segment":seg,"stage":"commercial_discovery_coverage",
                          "status":"partial" if errors and records else "evidence_unavailable" if errors or not pages else "dated_evidence" if records else "no_dated_evidence",
                          "dated_records":len(records),"accessible_pages":len(pages),"source_errors":len(errors)})
            trace.append({"company":vendor["name"],"segment":seg,"stage":"evidence","records":records})
            if not records or cfg.get("stage")=="discovery": continue
            verified,events=research_facts(vendor["name"],seg,records,start,end,config,ask)
            findings.extend(verified)
            for event in events:
                trace.append({"company":vendor["name"],"segment":seg,**event})
                if event["issues"]:
                    rejected.append({"company":vendor["name"],"segment":seg,**event})
            trace.append({"company":vendor["name"],"segment":seg,"stage":"analysis","pages":[p["url"] for p in pages],"proposed":sum(e.get("proposed",0) for e in events),"accepted":len(verified)})
        except Exception as exc:
            errors.append({"company":vendor["name"],"segment":seg,**diagnostic(exc,"analysis"),**getattr(exc,"safe_detail",{})})
    return finish()

def qualify_by_vendor(rows, config):
    # Independent challenger batches never mix vendors: every HTTP attempt
    # (including repairs) is attributable to exactly one organization.
    accepted=[];held=[];events=[]
    for vendor in dict.fromkeys(f["company"] for f in rows):
        a,h,e=qualify([f for f in rows if f["company"]==vendor],{**config,"vendor":vendor})
        accepted.extend(a);held.extend(h);events.extend(e)
    return accepted,held,events

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--company",action="append")
    p.add_argument("--end",type=date.fromisoformat,default=datetime.now(ZoneInfo("Asia/Kolkata")).date()-timedelta(days=1))
    p.add_argument("--history-state",type=Path,default=None)
    p.add_argument("--stage",choices=("full","discovery","reviewed-extraction","qualification"),default="full")
    p.add_argument("--captured-audit",type=Path,help="Existing private qualification-audit.json for diagnostic qualification only")
    p.add_argument("--budget-config",type=Path)
    p.add_argument("--scheduler-mode",choices=("off","shadow","preferred"),default="off")
    p.add_argument("--scheduler-inbox",type=Path)
    args=p.parse_args(); start=args.end-timedelta(days=6)
    if (args.stage=="qualification") != bool(args.captured_audit): p.error("--captured-audit is required only for qualification")
    if args.stage=="qualification":
        config=settings(); config["budget"]=Budget(load_policy(args.budget_config)); usage=[]; config["usage_log"]=usage
        rows=json.loads(args.captured_audit.read_text())["raw_findings"]
        if args.company: rows=[r for r in rows if r["company"] in args.company]
        qualified,held,events=qualify_by_vendor(rows,config)
        out=ROOT/"private_data";out.mkdir(exist_ok=True)
        (out/"qualification-stage-diagnostic.json").write_text(json.dumps({"status":"diagnostic_only","qualified":qualified,"held":held,"events":events,"provider_usage":config["budget"].report(),"usage":usage},indent=2)+"\n")
        return 0
    cfg=json.loads((ROOT/"config/research.json").read_text())
    config=settings(require_key=args.stage!="discovery"); config["budget"]=Budget(load_policy(args.budget_config)); usage=[]; config["usage_log"]=usage
    cfg["stage"]=args.stage
    vendors=select_vendors(json.loads((ROOT/"site/vendors.json").read_text()),args.company)
    # Load the full registry for the handoff contract, but retain --company behavior.
    registry=json.loads((ROOT/"site/vendors.json").read_text())
    scheduler_report,intake=load_intake(args.scheduler_inbox,registry,cfg,start,args.end) if args.scheduler_mode!="off" else ({"status":"disabled","reason":"mode_off"}, {})
    cfg["scheduler_mode"]=args.scheduler_mode
    cfg["scheduler_intake"]=intake
    findings=[]; health=[]; errors=[]; trace=[]; rejected=[]
    collector=Collector(timeout=15)
    from .history import History
    history=History(args.history_state) if args.history_state else None
    # Engineering-only runs use lazy discovery; no paid preflight before feeds.
    cfg["search_preflight"]={"status":"deferred","reason":"provider_validated_on_first_real_search"}
    print("Search preflight:",json.dumps(cfg["search_preflight"]),flush=True)
    if cfg["search_preflight"]["status"]=="failed":
        errors.append({"stage":"search_preflight",**cfg["search_preflight"]})
    for vendor in vendors:
        f,h,e=run_vendor(vendor,start,args.end,collector,config,cfg,usage,trace,rejected,history=history)
        findings.extend(f); health.extend(h); errors.extend(e)
        print(vendor["name"],len(f),"findings",len(e),"errors",flush=True)
    unique={}
    for f in findings:
        key=(f["company"],f["segment"],f["published_at"],f["evidence_id"],re.sub(r"[^a-z0-9]","",f["title"].lower()),tuple(sorted(c["claim_id"] for c in f.get("verified_claims",[]) if c["kind"]=="change")))
        unique.setdefault(key,f)
    findings=list(unique.values())
    raw_findings=findings
    qualified,held,quality_events=qualify_by_vendor(raw_findings,config) if args.stage=="full" else ([],[],[])
    findings,duplicates=consolidate_sources(qualified)
    trace.extend(quality_events)
    quality=quality_metrics(findings,held,duplicates)
    evidence_coverage=[x for x in trace if x.get("stage")=="evidence_coverage"]
    extraction_coverage=[x for x in trace if x.get("stage")=="extraction_coverage"]
    budget_report=config["budget"].report()
    state="partial" if args.stage!="full" or budget_report["status"]=="partial" or errors or any(x.get("status") in ("partial","evidence_unavailable") for x in trace if x.get("stage")=="commercial_discovery_coverage") or quality["unresolved"] or any(x["status"] in ("partial","evidence_unavailable") for x in evidence_coverage) or any(x["unresolved_records"] for x in extraction_coverage) else "complete"
    if not any(h["status"]=="accessible" for h in health): state="failed"
    report={"week_start":str(start),"week_end":str(args.end),"status":"draft","execution_status":state,
            "pipeline_stage":args.stage,"provider_usage":budget_report,"provider":config["provider"],"model":config["model"],"companies_attempted":[v["name"] for v in vendors],
            "coverage":health,"evidence_coverage":evidence_coverage,"extraction_coverage":extraction_coverage,"discovery_metrics":[x for x in trace if x.get("stage")=="discovery_metrics"],"commercial_discovery_coverage":[x for x in trace if x.get("stage")=="commercial_discovery_coverage"],"findings":findings,"qualification_metrics":quality,"claim_metrics":claim_metrics(trace),"errors":errors,"search_preflight":cfg["search_preflight"],
            "notice":"Model-reviewed drafts; verify original sources before publishing. No findings does not establish no releases."}
    # Operational metrics are measurements, not evidence of unseen releases.
    live={"organizations":len(vendors),"sources_attempted":len(health),
          "accessible_sources":sum(h["status"]=="accessible" for h in health),
          "source_errors":sum(h["status"]=="error" for h in health),
          "search_calls":sum(u.get("web_tool_calls",0) or 0 for u in usage),
          "tokens":sum(sum(provider_tokens(u.get("usage")) or (0,0)) for u in usage),
          "search_tokens":sum(sum(provider_tokens(u.get("usage")) or (0,0)) for u in usage if u.get("kind")=="search"),
          "qualified_findings":len(findings),"precision":"requires independent labels for newly observed findings"}
    if history:
        live["cache"]=dict(history.metrics)
    baseline=json.loads((ROOT/"config/incremental_baseline.json").read_text())
    if str(start)==baseline["window_start"] and str(args.end)==baseline["window_end"] and not args.company:
        refs={(x["company"],x["segment"],x["source_url"],x["date"]):x["prior_title"] for x in baseline["reference_sources"]}
        observed={(e["company"],e["segment"],r["source_url"],r["published_at"]) for e in trace if e.get("stage")=="evidence" for r in e["records"]}
        qualified={(f["company"],f["segment"],f["source_url"],f["published_at"]) for f in findings}
        live["historical_reference"]={"sources":len(refs),"observed":len(observed & refs.keys()),"qualified":len(qualified & refs.keys()),"qualified_source_recall":len(qualified & refs.keys())/len(refs)}
    scheduler_report.update(mode=args.scheduler_mode,routes=[e for e in trace if e.get("stage")=="scheduler_route"])
    scheduler_report["comparison"]=compare_scheduler(intake,trace,findings) if intake else None
    report["scheduler_intake"]=scheduler_report
    report["live_metrics"]=live
    out=ROOT/"private_data" if args.stage=="full" else ROOT/"private_data"/("stage-"+args.stage); out.mkdir(parents=True,exist_ok=True)
    for name,obj in {"weekly-digest":report,"qualification-audit":{"metrics":quality,"held":held,"duplicates":duplicates,"raw_findings":raw_findings},"source-health":health,"research-trace":trace,"rejected-findings":rejected,
                     "llm-usage":usage,"provider-usage":budget_report,"scheduler-intake":scheduler_report,"search-preflight":cfg["search_preflight"],"execution-summary":{"provider_usage":budget_report,"scheduler_intake":scheduler_report,"live_metrics":live,"status":state,"companies":len(vendors),"findings":len(findings),"errors":len(errors),"evidence_coverage":evidence_coverage,"extraction_coverage":extraction_coverage,"claim_metrics":claim_metrics(trace)}}.items():
        (out/(name+".json")).write_text(json.dumps(obj,indent=2)+"\n")
    if history and args.stage=="full":
        for event in trace:
            if event.get("stage")=="evidence":
                history.observe(event["company"],event["segment"],event["records"],findings)
        history.save()
        (out/"history-metrics.json").write_text(json.dumps(history.metrics,indent=2)+"\n")
    write_reports(report,out)
    if state=="partial": print("::warning::Partial research coverage; inspect source-health and digest artifacts.")
    return 1 if state=="failed" else 0

if __name__=="__main__": raise SystemExit(main())
