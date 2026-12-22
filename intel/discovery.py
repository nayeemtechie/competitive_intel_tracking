"""Deterministic URL hygiene and article-first discovery."""
import re
from .engineering import engineering_article
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode,urljoin
from html.parser import HTMLParser
TRACKING={"gclid","fbclid","msclkid","mc_cid","mc_eid","_hsenc","_hsmi"}
def clean_url(url):
    try:
        p=urlsplit(url.strip())
        if p.scheme!="https" or not p.hostname or p.username or p.password or p.port not in (None,443): return None
        pairs=[(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in TRACKING]
        return urlunsplit((p.scheme,p.netloc.lower(),p.path or "/",urlencode(pairs),""))
    except (ValueError,TypeError,AttributeError): return None
def candidate_skip_reason(url):
    """Only exclude discovered formats outside the supported HTML/XML parser."""
    path=urlsplit(url).path.rstrip("/").lower()
    if re.search(r"\.(?:pdf|zip|avif|png|jpe?g|gif|webp|svg|ico|mp[34]|mov|woff2?|css|js|pptx?|xlsx?|docx?)$",path):
        return "unsupported_asset"
    if path.endswith("/comments/feed"):
        return "comment_feed"
    return None

def release_index_evidence(pages, rules, start, end):
    """A configured index may avert a second paid query, never the first.
    Require a date-bound, product-specific versioned release section, not a listing.
    This is a discovery hint only: every record still faces normal review.
    """
    result=[]
    for rule in rules:
        for page in pages:
            if clean_url(page["url"])!=clean_url(rule["url"]): continue
            for record in page.get("evidence",[]):
                if clean_url(record.get("source_url",""))!=clean_url(rule["url"]): continue
                if not str(start)<=record.get("published_at","")<=str(end): continue
                if record.get("date_origin")!="visible_date_heading" or not record.get("date_quote"): continue
                lines=[x.strip() for x in record.get("text","").splitlines() if x.strip()]
                product=rule["product"].casefold()
                if product not in [x.casefold() for x in lines[:4]]: continue
                if not any("release notes" in x.casefold() and product in x.casefold() for x in lines[:5]): continue
                if not any(re.match(r"^\d+(?:\.\d+){1,3}:\s+.{40,}",x) for x in lines[2:]): continue
                if record.get("evidence_id"): result.append(record["evidence_id"])
    return sorted(set(result))

def index_children(index, rows, hosts, start, end, limit=4):
    """Bounded immediate child links of an explicitly registered news index.
    Link dates and labels rank candidates only; retrieval must verify evidence.
    """
    from .evidence import DATE_RE, parse_date
    base=urlsplit(index); prefix=base.path.rstrip("/")+"/"
    candidates=[]
    for row in rows:
        url=clean_url(row.get("url",""))
        if not url: continue
        p=urlsplit(url)
        if p.hostname!=base.hostname or p.hostname not in hosts or p.query or not p.path.startswith(prefix): continue
        slug=p.path[len(prefix):].strip("/")
        if not slug or "/" in slug or candidate_skip_reason(url) or irrelevant(url): continue
        label=row.get("label","")
        d=parse_date(label) if DATE_RE.search(label) else None
        candidate={**row,"url":url,"label":label}
        if d: candidate["published_at"]=d.isoformat()
        candidates.append(candidate)
    ranked=window_rank(candidates,hosts,start,end)
    # Prefer dates in the reporting window, then technical announcement
    # intent over generic corporate awards; do not exclude unknown dates.
    def priority(row):
        d=row.get("published_at")
        text=row["label"]+" "+urlsplit(row["url"]).path
        technical=bool(re.search(r"\b(?:launch|introduc\w*|announc\w*|model|agent|integration|enhanc\w*|sdk|api|optimizes?|ai)\b",text,re.I))
        corporate=bool(re.search(r"\b(?:award|recognized|recognition|gartner|financial|appoint\w*)\b",text,re.I))
        return (2 if d and str(start)<=d<=str(end) else -1 if d else 0,technical and not corporate)
    return sorted(ranked,key=priority,reverse=True)[:limit]

def article_score(url,label=""):
    path=urlsplit(url).path.strip("/").lower()
    parts=path.split("/")
    if not path or parts[-1] in {"blog","news","changelog","release-notes","docs","resources","updates","product","press-releases","press","whats-new"}: return 0
    if re.search(r"/(?:tag|category|author|page|label)/", "/"+path+"/"): return -1
    score=0
    if re.search(r"(?:blog|news|release|changelog|announcement|press|product-update|whats-new)",path): score+=4
    if len(parts[-1])>=15 and "-" in parts[-1]: score+=3
    if re.search(r"introduc|launch|release|enhanc|new feature|product update|available",label,re.I): score+=3
    return score
def rank_links(links,hosts):
    unique={}
    for x in links:
        u=clean_url(x.get("url",""))
        if not u or urlsplit(u).hostname not in hosts: continue
        label=x.get("label","")
        row={"url":u,"label":label}
        if u not in unique or article_score(u,label)>article_score(u,unique[u]["label"]): unique[u]=row
    return sorted(dedup_articles(unique.values()),key=lambda x:article_score(x["url"],x["label"]),reverse=True)
class Anchors(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.active=None;self.rows=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a": self.active=[dict(attrs).get("href",""),""]
    def handle_data(self,data):
        if self.active: self.active[1]+=data
    def handle_endtag(self,tag):
        if tag=="a" and self.active:
            self.rows.append(self.active);self.active=None
def article_links(html,base,hosts):
    p=Anchors();p.feed(html)
    rows=[]
    for u,label in p.rows:
        try:
            if u: rows.append({"url":urljoin(base,u),"label":" ".join(label.split())[:180]})
        except ValueError: continue
    return [r for r in rank_links(rows,hosts) if r["url"]!=clean_url(base) and article_score(r["url"],r["label"])>0][:80]
def search_prompt(vendor,start,end,hosts,fallback=False):
    sites=" OR ".join("site:"+h for h in sorted(hosts))
    objective=("Search alternative official technical docs, press release detail pages, and individual product blog posts; exclude changelog homepages and listing pages."
               if fallback else "Find individual dated release-note entries or launch articles, not homepages, category pages or generic changelog indexes.")
    from datetime import timedelta
    date_query=f"after:{start-timedelta(days=1)} before:{end+timedelta(days=1)}" if hasattr(start,"year") else f"{start} through {end}"
    return (f"{vendor} {start} through {end}. Use explicit search date operators {date_query}; verify publication date, not crawl date. {objective} Search queries restricted to ({sites}). "
            "Look for commerce search, product discovery, personalization, experimentation and API enhancements. "
            "Cite each original article URL separately with its publication date. If no individual article is found, say so. Do not invent URLs.")

# Locale prefixes are used only as deduplication keys, never rewritten for fetching.
LOCALE=re.compile(r"^/(?:de|fr|es|it|pt|ja|ko|zh|nl|en)(?:-[a-z]{2})?(?=/)",re.I)
def article_key(url):
    p=urlsplit(clean_url(url) or url)
    return (p.hostname,LOCALE.sub("",p.path).rstrip("/"),p.query)
def irrelevant(url):
    p=urlsplit(url).path.lower().strip("/")
    p=LOCALE.sub("","/"+p).strip("/")
    parts=p.split("/")
    if engineering_article(url):
        return any(x in {"newsletter","subscribe","subscription","login","signup","contact","privacy","terms","webinars","jobs","job"} for x in parts)
    return any(x in {"newsletter","subscribe","subscription","login","signup","contact","careers","privacy","terms","webinars"} or "newsletter" in x for x in parts) or (len(parts)==2 and parts[0]=="blog" and parts[1] in {"ai","ux","ecommerce","engineering","algolia","product"})
def dedup_articles(rows):
    out={}
    for row in rows:
        if irrelevant(row["url"]): continue
        key=article_key(row["url"])
        old=out.get(key)
        if old is None or (LOCALE.match(urlsplit(old["url"]).path) and not LOCALE.match(urlsplit(row["url"]).path)):
            out[key]=row
    return list(out.values())

def window_rank(rows,hosts,start,end,feature=None):
    """Rank hints, never promote URL/label dates into evidence."""
    def words(s): return set(re.findall(r"[a-z0-9]+",s.casefold()))
    target=words(feature or "")-{"the","a","an","and","of","for"}
    def priority(row):
        url=row["url"]; path=urlsplit(url).path; label=row.get("label","")
        hint=row.get("published_at")
        dated=2 if hint and str(start)<=hint<=str(end) else -2 if hint else 0
        years=set(re.findall(r"(?<!\d)(20\d{2})(?!\d)",path))
        year=1 if years&{str(start)[:4],str(end)[:4]} else -1 if years else 0
        exact=len(target&words(path+" "+label))
        generic=-1 if re.search(r"/(?:solutions|category|tag|author|page)/",path,re.I) else 0
        return (dated,year,generic,exact,article_score(url,label))
    candidates={}
    for row in rows:
        url=clean_url(row.get("url",""))
        if not url or urlsplit(url).hostname not in hosts or irrelevant(url): continue
        candidate={**row,"url":url,"label":row.get("label","")}
        key=article_key(url)
        if key not in candidates or priority(candidate)>priority(candidates[key]):
            candidates[key]=candidate
    return sorted(candidates.values(),key=lambda x:(tuple(-n for n in priority(x)),x["url"]))

def discovery_prompt(vendor,start,end,hosts,feature=None,fallback=False,engineering=False):
    base=search_prompt(vendor,start,end,hosts,fallback)
    focus=(" AI/ML systems, retrieval, recommendations, technical experiments and commerce architecture." if engineering else
           " Search and product discovery, semantic retrieval, recommendations, personalization, experimentation, APIs and product releases.")
    if feature:
        focus+=f' Search the exact phrase "{feature}" combined with vendor name, publication year and date window. Prefer original launch announcement over evergreen solution pages. If exact phrase fails, try its meaningful terms.'
    else:
        focus+=" Search category terms with the vendor and publication window; do not assume any specific feature name."
    if fallback: focus+=" Try alternate release-note and announcement query terms; prioritize individual dated entries over broad listing pages."
    return base+focus
