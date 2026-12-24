"""Build the public site into dist/: pre-rendered brief, permanent pages, archive, RSS.

Reads only the public site/ directory. No network, credentials or private data.
"""
import argparse
import json
import re
import shutil
from datetime import date, datetime, time, timedelta, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
BASE="https://ecommerce-personalization-radar.netlify.app"
NAME="Commerce Intelligence Radar"
TAGLINE="Evidence-led updates on commerce search, personalization and engineering."
PRIORITY={"lead":0,"notable":1,"brief":2}
SLUG=re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

def week_start(day):
    d=date.fromisoformat(day)
    return d-timedelta(days=d.weekday())

def label(d,year=True):
    return f"{d.day} {d:%b %Y}" if year else f"{d.day} {d:%b}"

def week_label(start):
    end=start+timedelta(days=6)
    return ("Week of "+(str(start.day) if start.month==end.month else label(start,start.year!=end.year))+"–"+label(end))

def ordered(rows):
    """Newest week first, then editorial priority, then newest."""
    return sorted(rows,key=lambda x:(-week_start(x["published_at"]).toordinal(),PRIORITY.get(x.get("priority"),1),
                                     -date.fromisoformat(x["published_at"]).toordinal(),x["title"]))

def approved(rows):
    out=[]
    for x in rows:
        if x.get("status")!="approved": continue
        u=urlsplit(x["source_url"])
        if u.scheme!="https" or not u.hostname or u.username or u.password: raise ValueError("Unsafe source URL: "+x["id"])
        if not SLUG.fullmatch(x.get("slug","")): raise ValueError("Missing or invalid slug: "+x["id"])
        out.append(x)
    if len({x["slug"] for x in out})!=len(out): raise ValueError("Duplicate slug")
    return ordered(out)

def card(x,heading="h3",linked=True):
    # Keep the structure in step with finding() in site/dashboard.js.
    e=escape
    kind="Engineering research" if x.get("intelligence_type")=="engineering" else x.get("maturity")
    title=e(x["title"])
    if linked: title=f'<a href="/d/{x["slug"]}/">{title}</a>'
    parts=[f'<article class="finding{" lead" if x.get("priority")=="lead" else ""}" data-segment="{e(x["segment"])}"><div class="finding-meta">',
           f'<p class="company">{e(x["company"])}</p><p class="date">{label(date.fromisoformat(x["published_at"]))}</p><p class="segment">{e(x["segment"])}</p>']
    if kind and kind!="unknown": parts.append(f'<p class="type">{e(kind)}</p>')
    parts.append(f'</div><div class="finding-content"><{heading}>{title}</{heading}><p class="summary">{e(x["summary"])}</p>')
    if x.get("why_it_matters"): parts.append(f'<div class="why"><h4>Why it matters</h4><p>{e(x["why_it_matters"])}</p></div>')
    parts.append('<div class="finding-bottom">')
    if x.get("technology_topics"): parts.append('<div class="topics">'+"".join(f'<span class="topic">{e(t)}</span>' for t in x["technology_topics"])+"</div>")
    parts.append(f'<a class="source-link" href="{e(x["source_url"])}" target="_blank" rel="noopener noreferrer">View original source ↗</a></div>')
    views=[(t,c,x.get(k)) for t,c,k in (("Product owner perspective","product-perspective","owner_value"),("Architecture perspective","architecture-perspective","architecture")) if x.get(k)]
    if views:
        parts.append(f'<details class="analysis"{"" if linked else " open"}><summary>Product &amp; architecture perspectives</summary><div class="perspectives">'
                     +"".join(f'<div class="{c}"><h4>{t}</h4><p>{e(v)}</p></div>' for t,c,v in views)+"</div></details>")
    return "".join(parts)+"</div></article>"

def grouped(rows,heading="h3"):
    out=[];current=None
    for x in rows:
        start=week_start(x["published_at"])
        if start!=current:
            current=start
            out.append(f'<h3 class="week-heading"><a href="/weeks/{start+timedelta(days=6)}/">{week_label(start)}</a></h3>')
        out.append(card(x,heading))
    return "".join(out)

def meta(title,description,path,kind="website"):
    e=escape;url=BASE+path
    return (f'<title>{e(title)}</title><meta name="description" content="{e(description)}"><link rel="canonical" href="{url}">'
            f'<meta property="og:type" content="{kind}"><meta property="og:site_name" content="{NAME}"><meta property="og:title" content="{e(title)}">'
            f'<meta property="og:description" content="{e(description)}"><meta property="og:url" content="{url}"><meta name="twitter:card" content="summary">')

def shell(template,head,body):
    """Reuse the header and footer of site/index.html so there is one source."""
    header=re.search(r"<header class=\"site-header\">.*?</header>",template,re.S)[0]
    header=header.replace('href="#','href="/#').replace(re.search(r'\s*<button id="print".*?</button>',header,re.S)[0],"")
    footer=re.search(r"<footer>.*?</footer>",template,re.S)[0]
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'{head}<link rel="alternate" type="application/rss+xml" title="{NAME}" href="/feed.xml"><link rel="stylesheet" href="/dashboard.css"></head>'
            f'<body><a class="skip" href="#main">Skip to content</a>{header}<main id="main" class="page">{body}{footer}</main></body></html>\n')

def summary_text(x):
    text=x.get("why_it_matters") or x["summary"]
    return text if len(text)<=200 else text[:200].rsplit(" ",1)[0]+"…"

def feed(rows):
    e=escape
    items="".join(f'<item><title>{e(x["company"]+": "+x["title"])}</title><link>{BASE}/d/{x["slug"]}/</link><guid isPermaLink="true">{BASE}/d/{x["slug"]}/</guid>'
                  f'<pubDate>{format_datetime(datetime.combine(date.fromisoformat(x["published_at"]),time(),timezone.utc))}</pubDate><category>{e(x["segment"])}</category>'
                  f'<description>{e(x["summary"]+(" Why it matters: "+x["why_it_matters"] if x.get("why_it_matters") else ""))}</description></item>' for x in rows[:50])
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>{NAME}</title><link>{BASE}/</link>'
            f'<description>{TAGLINE}</description><language>en</language><atom:link href="{BASE}/feed.xml" rel="self" type="application/rss+xml"/>{items}</channel></rss>\n')

def fill(template,marker,html):
    pattern=re.compile(f"<!-- {marker} -->.*?<!-- /{marker} -->",re.S)
    if len(pattern.findall(template))!=1: raise ValueError("Template marker missing: "+marker)
    return pattern.sub(lambda _:html,template)

def build(site=ROOT/"site",out=ROOT/"dist"):
    rows=approved(json.loads((site/"updates.json").read_text()))
    template=(site/"index.html").read_text()
    if out.exists(): shutil.rmtree(out)
    shutil.copytree(site,out)
    paths=["/"]
    def page(path,head,body):
        target=out/path.strip("/")/"index.html";target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(shell(template,head,body));paths.append(path)
    home=fill(template,"meta",meta(NAME,TAGLINE,"/"))
    if rows: home=fill(fill(home,"findings",grouped(rows[:8])),"latest-week",week_label(week_start(rows[0]["published_at"])))
    (out/"index.html").write_text(home)
    weeks={}
    for x in rows:
        weeks.setdefault(week_start(x["published_at"]),[]).append(x)
        end=week_start(x["published_at"])+timedelta(days=6)
        page(f'/d/{x["slug"]}/',meta(f'{x["title"]} — {x["company"]}',summary_text(x),f'/d/{x["slug"]}/',"article"),
             f'<p class="crumb"><a href="/weeks/{end}/">← {week_label(week_start(x["published_at"]))}</a></p>{card(x,"h1",False)}')
    listing=[]
    for start,items in weeks.items():
        path=f"/weeks/{start+timedelta(days=6)}/";title=week_label(start);n=len(items)
        count=f'{n} development{"" if n==1 else "s"}'
        page(path,meta(f"{title} — {NAME}",count+": "+"; ".join(x["title"] for x in items[:3]),path),
             f'<p class="crumb"><a href="/weeks/">← All weeks</a></p><h1>{title}</h1><p class="lede">{count}</p><div class="findings">{"".join(card(x,"h2") for x in items)}</div>')
        listing.append(f'<li><a href="{path}">{title}</a><span>{count}</span><p>{escape("; ".join(x["title"] for x in items[:3]))}</p></li>')
    page("/weeks/",meta("Weekly archive — "+NAME,"Every published week, newest first.","/weeks/"),
         '<h1>Weekly archive</h1><p class="lede">Every published week, newest first.</p>'+(f'<ul class="weeks">{"".join(listing)}</ul>' if listing else "<p>Nothing published yet.</p>"))
    (out/"404.html").write_text(shell(template,f'<title>Page not found — {NAME}</title><meta name="robots" content="noindex">',
        '<h1>Page not found</h1><p class="lede">This page does not exist, or the development was withdrawn. <a href="/">Go to the latest brief</a>.</p>'))
    (out/"feed.xml").write_text(feed(rows))
    (out/"sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+"".join(f"<url><loc>{BASE}{p}</loc></url>" for p in paths)+"</urlset>\n")
    (out/"robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n")
    return len(rows),len(weeks)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=ROOT/"dist")
    out=p.parse_args().out.resolve()
    if out==ROOT or out in ROOT.parents or out==(ROOT/"site") or (out.exists() and out.name!="dist"): p.error("Unsafe output directory")
    print("Built %d developments across %d weeks"%build(out=out))
if __name__=="__main__": main()
