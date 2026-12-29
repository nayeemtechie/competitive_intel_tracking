"""Build the public site into dist/. Reads only site/; no network or credentials."""
import argparse
import json
import os
import re
import shutil
from datetime import date, datetime, time, timedelta, timezone
from email.utils import format_datetime
from html import escape as e
from pathlib import Path
from urllib.parse import quote, urlsplit
from . import editions
from .editions import BEATS, SLUG, safe_url

ROOT=Path(__file__).resolve().parents[1]
NETLIFY="https://ecommerce-personalization-radar.netlify.app"

def base_url(value):
    """Netlify sets URL to the site's primary domain, so a custom domain needs no code change."""
    u=urlsplit(value or NETLIFY)
    if u.scheme!="https" or not u.hostname or u.path.strip("/") or u.query or u.fragment or u.username or u.port: raise ValueError("Invalid site URL: "+value)
    return "https://"+u.hostname

BASE=base_url(os.environ.get("URL"))
NAME="Commerce Intelligence Radar"
TAGLINE="The week in retail technology: what changed, and why it matters."
PRIORITY={"lead":0,"notable":1,"brief":2}
SEGMENT_BEAT={"Search & Discovery":"Search & personalization","Content Personalization":"Search & personalization",
              "Retail & Marketplace Engineering":"Engineering","Adjacent Commerce Engineering":"Engineering"}
SOURCE_LABEL={"checked":"Evidence checked","official":"Official source","press":"Press report"}
HOME_WEEKS=2

def week_start(day):
    d=date.fromisoformat(day)
    return d-timedelta(days=d.weekday())

def label(d,year=True):
    return f"{d.day} {d:%b %Y}" if year else f"{d.day} {d:%b}"

def week_label(start):
    end=start+timedelta(days=6)
    return "Week of "+(str(start.day) if start.month==end.month else label(start,start.year!=end.year))+"–"+label(end)

def from_update(x):
    """A development verified by the research pipeline."""
    if not safe_url(x["source_url"]): raise ValueError("Unsafe source URL: "+x["id"])
    if not SLUG.fullmatch(x.get("slug","")): raise ValueError("Missing or invalid slug: "+x["id"])
    return {"slug":x["slug"],"beat":SEGMENT_BEAT[x["segment"]],"organization":x["company"],"headline":x["title"],"summary":x["summary"],
            "why_it_matters":x.get("why_it_matters",""),"published_at":x["published_at"],"source_name":urlsplit(x["source_url"]).hostname.removeprefix("www."),
            "source_url":x["source_url"],"source_type":"checked","rank":PRIORITY.get(x.get("priority"),1),
            "notes":[(t,x[k]) for t,k in (("For product teams","owner_value"),("How it was built","architecture")) if x.get(k)]}

def collect(updates,papers):
    rows=[from_update(x) for x in updates if x.get("status")=="approved"]
    rows+=[{**s,"rank":0 if s.get("lead") else 1,"notes":[]} for p in papers for s in p["stories"]]
    slugs=[x["slug"] for x in rows]
    if len(slugs)!=len(set(slugs)): raise ValueError("Duplicate story address: "+", ".join(sorted({s for s in slugs if slugs.count(s)>1})))
    for p in papers:
        for t in p["trends"]:
            missing=set(t["stories"])-set(slugs)
            if missing: raise ValueError("Trend links to unknown stories: "+", ".join(sorted(missing)))
    # Newest week, then lead stories, then newest.
    return sorted(rows,key=lambda x:(-week_start(x["published_at"]).toordinal(),x["rank"],-date.fromisoformat(x["published_at"]).toordinal(),x["headline"]))

def by_week(rows):
    weeks={}
    for x in rows: weeks.setdefault(week_start(x["published_at"]),[]).append(x)
    return weeks

def week_path(start): return f"/weeks/{start+timedelta(days=6)}/"

def source(x):
    return (f'<p class="source"><a href="{e(x["source_url"])}" target="_blank" rel="noopener noreferrer">Read at {e(x["source_name"])}</a>'
            f'<span class="kind {x["source_type"]}">{SOURCE_LABEL[x["source_type"]]}</span></p>')

def why(x): return f'<p class="why"><strong>Why it matters</strong> {e(x["why_it_matters"])}</p>' if x["why_it_matters"] else ""

def when(x): return f'<time datetime="{x["published_at"]}">{label(date.fromisoformat(x["published_at"]))}</time>'

def story(x,level="h3"):
    return (f'<article class="story{" lead" if x["rank"]==0 else ""}" id="{x["slug"]}" data-beat="{e(x["beat"])}"><div class="meta"><p class="beat">{e(x["beat"])}</p>{when(x)}</div>'
            f'<div><{level}><a href="/d/{x["slug"]}/">{e(x["headline"])}</a></{level}><p>{e(x["summary"])}</p>{why(x)}{source(x)}</div></article>')

def receipt(rows,start):
    lines="".join(f'<li data-beat="{e(x["beat"])}"><a href="/d/{x["slug"]}/"><span>{e(x["beat"])}</span><i aria-hidden="true"></i><b>{e(x["organization"])}</b></a></li>' for x in sorted(rows,key=lambda x:(BEATS.index(x["beat"]),x["organization"])))
    n=len(rows)
    return (f'<aside class="receipt" aria-labelledby="receipt-title"><div><h2 id="receipt-title">The week, itemised</h2><ul>{lines}</ul>'
            f'<p class="total"><span>Total</span><b>{n} {"story" if n==1 else "stories"}</b></p><a class="full" href="{week_path(start)}">Read the full week</a></div></aside>')

def hero(rows,start):
    x=rows[0]
    return (f'<section class="ticket"><div class="wrap ticket-grid"><div class="ticket-lead"><p class="week">{week_label(start)}</p>'
            f'<h1><a href="/d/{x["slug"]}/">{e(x["headline"])}</a></h1><p class="deck">{e(x["summary"])}</p>{why(x)}{source(x)}</div>{receipt(rows,start)}</div></section>')

def trends(papers,index):
    paper=next((p for p in papers if p["trends"]),None)
    if not paper: return ""
    items="".join(f'<article><h3>{e(t["title"])}</h3><p>{e(t["take"])}</p><ul>'+"".join(f'<li><a href="/d/{s}/">{e(index[s]["headline"])}</a></li>' for s in t["stories"])+"</ul></article>" for t in paper["trends"])
    return f'<section class="wrap trends" id="trends"><h2>What these stories add up to</h2><div class="trend-grid">{items}</div></section>'

def filters(rows):
    present=[b for b in BEATS if any(x["beat"]==b for x in rows)]
    return ('<div class="filters" role="group" aria-label="Filter stories by topic" hidden><button type="button" data-filter="" aria-pressed="true">All topics</button>'
            +"".join(f'<button type="button" data-filter="{e(b)}" aria-pressed="false">{e(b)}</button>' for b in present)+'</div><p class="filter-status" role="status"></p>')

def meta(title,description,path,kind="website"):
    url=BASE+path
    return (f'<title>{e(title)}</title><meta name="description" content="{e(description)}"><link rel="canonical" href="{url}">'
            f'<meta property="og:type" content="{kind}"><meta property="og:site_name" content="{NAME}"><meta property="og:title" content="{e(title)}">'
            f'<meta property="og:description" content="{e(description)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{BASE}/share.png">'
            f'<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="{NAME}: the week in retail technology"><meta name="twitter:card" content="summary_large_image">')

def shell(head,body,path):
    nav="".join(f'<a href="{p}"{" aria-current=page" if p==path else ""}>{t}</a>' for t,p in (("This week","/"),("Archive","/weeks/"),("Watchlist","/watchlist/"),("How it works","/about/")))
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#FFD60A">'
            f'{head}<link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="alternate" type="application/rss+xml" title="{NAME}" href="/feed.xml">'
            '<link rel="preload" href="/fonts/sofia-sans-condensed-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/site.css"><script src="/site.js" defer></script></head>'
            f'<body><a class="skip" href="#main">Skip to content</a><header class="site"><div class="wrap"><a class="brand" href="/">Commerce Intelligence Radar</a><nav aria-label="Main">{nav}</nav></div></header>'
            f'<main id="main">{body}</main><footer class="site"><div class="wrap"><p>A personal project by <a href="https://www.linkedin.com/in/nayeemuddinm/" target="_blank" rel="noopener noreferrer">Nayeem</a>. Every story is reviewed before it is published.</p><p class="also"><a href="https://ai.nayeemuddin.com/">AI Pulse</a><a href="https://nayeemuddin.com/">Tech Made Easy</a><a href="/feed.xml">Follow by RSS</a></p></div></footer></body></html>\n')

def short(text): return text if len(text)<=200 else text[:200].rsplit(" ",1)[0]+"…"

def feed(rows):
    items="".join(f'<item><title>{e(x["headline"])}</title><link>{BASE}/d/{x["slug"]}/</link><guid isPermaLink="true">{BASE}/d/{x["slug"]}/</guid>'
                  f'<pubDate>{format_datetime(datetime.combine(date.fromisoformat(x["published_at"]),time(),timezone.utc))}</pubDate><category>{e(x["beat"])}</category>'
                  f'<description>{e(x["summary"]+(" Why it matters: "+x["why_it_matters"] if x["why_it_matters"] else ""))}</description></item>' for x in rows[:50])
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>{NAME}</title><link>{BASE}/</link>'
            f'<description>{TAGLINE}</description><language>en</language><atom:link href="{BASE}/feed.xml" rel="self" type="application/rss+xml"/>{items}</channel></rss>\n')

def share(path,title):
    return (f'<p class="share"><a href="https://www.linkedin.com/sharing/share-offsite/?url={quote(BASE+path,safe="")}" target="_blank" rel="noopener noreferrer">Share on LinkedIn</a>'
            f'<button type="button" data-print hidden>Print or save as PDF</button></p>')

def watchlist(vendors):
    groups={}
    for v in vendors:
        for s in v["segments"]: groups.setdefault(s,[]).append(v)
    body="".join(f'<section><h2>{e(s)}</h2><ul class="vendors">'+"".join(f'<li><b>{e(v["name"])}</b>'+"".join(f'<a href="{e(x["url"])}" target="_blank" rel="noopener noreferrer">{e(urlsplit(x["url"]).hostname.removeprefix("www."))}</a>' for x in v["sources"] if x["segment"]==s and safe_url(x["url"]))+"</li>" for v in sorted(vs,key=lambda v:v["name"].lower()))+"</ul></section>" for s,vs in groups.items())
    return f'<div class="wrap page"><h1>Watchlist</h1><p class="deck">{len(vendors)} organizations whose official sources are checked every week for the evidence-checked stories.</p>{body}</div>'

ABOUT='''<div class="wrap page prose"><h1>How it works</h1><p class="deck">Each week covers retail technology from AI shopping to the warehouse, in plain words, with a link to the source.</p>
<h2>What the source labels mean</h2><dl><dt><span class="kind checked">Evidence checked</span></dt><dd>An automated pipeline matched each claim to the exact words of an official source, and a person approved it.</dd>
<dt><span class="kind official">Official source</span></dt><dd>The link goes to the company's own announcement. Companies describe their own work favourably, so read performance claims with that in mind.</dd>
<dt><span class="kind press">Press report</span></dt><dd>The link goes to a news site or trade publication. The company may not have confirmed every detail.</dd></dl>
<h2>What is opinion</h2><p>“Why it matters” and the weekly trends are opinion. The summaries stick to what the source says.</p>
<h2>Corrections</h2><p>Mistakes are corrected on the same page. A story that turns out to be wrong is removed.</p></div>'''

def build(site=ROOT/"site",out=ROOT/"dist"):
    papers=editions.load(site/"editions")
    rows=collect(json.loads((site/"updates.json").read_text()),papers)
    vendors=json.loads((site/"vendors.json").read_text())
    index={x["slug"]:x for x in rows};weeks=by_week(rows)
    if out.exists(): shutil.rmtree(out)
    shutil.copytree(site,out)
    paths=[]
    def page(path,head,body):
        target=out/path.strip("/")/"index.html";target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(shell(head,body,path));paths.append(path)
    if rows:
        latest=next(iter(weeks));recent=list(weeks.items())[:HOME_WEEKS]
        shown=[x for _,xs in recent for x in xs if x is not rows[0]]
        body=hero(weeks[latest],latest)+trends(papers,index)+f'<section class="wrap" id="stories"><h2 class="visually-hidden">All stories</h2>{filters(shown)}'
        for start,xs in recent:
            xs=[x for x in xs if x is not rows[0]]
            if xs: body+=f'<section class="week-group"><h2><a href="{week_path(start)}">{"Also this week" if start==latest else week_label(start)}</a></h2>{"".join(story(x) for x in xs)}</section>'
        body+='<p class="more"><a href="/weeks/">See every week</a></p></section>'
    else: body='<div class="wrap page"><h1>The first edition is on its way</h1><p class="deck">Stories appear here once they have been reviewed.</p></div>'
    page("/",meta(NAME+": the week in retail technology",TAGLINE,"/"),body)
    for x in rows:
        start=week_start(x["published_at"]);path=f'/d/{x["slug"]}/'
        notes="".join(f"<h2>{t}</h2><p>{e(v)}</p>" for t,v in x["notes"])
        related=[y for y in rows if y["beat"]==x["beat"] and y is not x][:3]
        more=f'<h2>More on {e(x["beat"])}</h2><ul class="related">'+"".join(f'<li><a href="/d/{y["slug"]}/">{e(y["headline"])}</a></li>' for y in related)+"</ul>" if related else ""
        page(path,meta(x["headline"],short(x["why_it_matters"] or x["summary"]),path,"article"),
             f'<article class="wrap page prose"><p class="crumb"><a href="{week_path(start)}">{week_label(start)}</a></p><h1>{e(x["headline"])}</h1><p class="byline"><b>{e(x["beat"])}</b> {when(x)}</p>'
             f'<p class="deck">{e(x["summary"])}</p>{why(x)}{source(x)}{notes}{share(path,x["headline"])}{more}</article>')
    listing=""
    for start,xs in weeks.items():
        path=week_path(start);title=week_label(start)
        page(path,meta(f"{title} in retail technology",short("; ".join(x["headline"] for x in xs[:3])),path),
             f'<div class="wrap page wide"><p class="crumb"><a href="/weeks/">All weeks</a></p><h1>{title}</h1>{share(path,title)}{filters(xs)}{"".join(story(x,"h2") for x in xs)}</div>')
        listing+=f'<section class="week-group"><h2><a href="{path}">{title}</a></h2><ul class="headlines">'+"".join(f'<li data-beat="{e(x["beat"])}"><span>{e(x["beat"])}</span><a href="/d/{x["slug"]}/">{e(x["headline"])}</a></li>' for x in xs)+"</ul></section>"
    page("/weeks/",meta("Archive: "+NAME,"Every story, week by week.","/weeks/"),f'<div class="wrap page wide"><h1>Archive</h1><p class="deck">Every story, week by week.</p>{filters(rows)}{listing}</div>')
    page("/watchlist/",meta("Watchlist: "+NAME,"The organizations and official sources checked every week.","/watchlist/"),watchlist(vendors))
    page("/about/",meta("How it works: "+NAME,"How stories are chosen, sourced and labelled.","/about/"),ABOUT)
    (out/"404.html").write_text(shell(f'<title>Page not found: {NAME}</title><meta name="robots" content="noindex">','<div class="wrap page"><h1>Page not found</h1><p class="deck">The address may be wrong, or the story was removed. <a href="/">Go to this week</a> or <a href="/weeks/">browse the archive</a>.</p></div>',""))
    (out/"feed.xml").write_text(feed(rows))
    (out/"sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+"".join(f"<url><loc>{BASE}{p}</loc></url>" for p in paths)+"</urlset>\n")
    (out/"robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n")
    # Once a custom domain is primary, send old links to the same page there. Previews use other hosts.
    if BASE!=NETLIFY: (out/"_redirects").write_text(f"{NETLIFY}/* {BASE}/:splat 301!\n")
    return len(rows),len(weeks)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=ROOT/"dist")
    out=p.parse_args().out.resolve()
    if out==ROOT or out in ROOT.parents or out==(ROOT/"site") or (out.exists() and out.name!="dist"): p.error("Unsafe output directory")
    try: print("Built %d stories across %d weeks"%build(out=out))
    except (ValueError,KeyError,TypeError) as exc: p.error("Cannot build the site: "+str(exc))
if __name__=="__main__": main()
