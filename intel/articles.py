"""Strict engineering article isolation; feed dates are discovery hints only."""
import hashlib
import json
import re
from datetime import date
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from .evidence import norm,parse_date
from .discovery import article_key,clean_url

def feed_date(value):
    if not isinstance(value,str) or not value.strip(): return None
    try: return parsedate_to_datetime(value).date().isoformat()
    except (ValueError,TypeError,OverflowError): pass
    d=parse_date(value)
    return d.isoformat() if d else None

def listing_url(url):
    path=urlsplit(url).path.strip("/").lower()
    parts=path.split("/")
    return not path or any(x in {"topics","topic","tags","tag","category","categories","archive","archives","feed","feeds","authors","author","page"} for x in parts) or parts[-1] in {"blog","engineering","engineering-blog","tech-blog","post.html","news","index.html","latest","rss","blog.atom"}

def same_article(url,other):
    u=clean_url(other)
    return bool(u and article_key(url)==article_key(u))

ARTICLE_TYPES={"Article","BlogPosting","NewsArticle","TechArticle","ScholarlyArticle"}
VOID={"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
SKIP={"nav","footer","aside","script","style","noscript","svg","template","form"}
BLOCK={"p","div","section","article","li","h1","h2","h3","h4","h5","br","pre","blockquote"}
NOISE=re.compile(r"(?:^|[\s_-])(?:related|recommended|recommendations|newsletter|subscribe|sidebar|breadcrumb|pagination|social-share|author-bio|read-next|more-articles|article-card|post-card|blog-card)(?:$|[\s_-])",re.I)

class ArticleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]; self.regions=[]; self.h1=[]; self.meta=[]; self.canon=[]; self.og=[]; self.ld=[]; self.script=None
        self.article_count=0; self.listing_schema=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs); parent=self.stack[-1] if self.stack else {}
        hidden=parent.get("hidden",False) or tag in SKIP or bool(NOISE.search((a.get("class") or "")+" "+(a.get("id") or "")))
        region=parent.get("region")
        if tag=="article" and not hidden: self.article_count+=1
        explicit=(a.get("itemprop")=="articleBody" or bool(re.search(r"(?:^|[\s_-])(?:article-body|article-content|post-content|post-body|blog-content|blog-post-content|rich-text)(?:$|[\s_-])",a.get("class") or "",re.I)))
        if not hidden and (explicit or tag=="article" or tag=="main") and (region is None or explicit):
            region={"kind":"explicit_body" if explicit else tag,"parts":[],"dates":[],"paragraphs":[]}
            self.regions.append(region)
        frame={"tag":tag,"hidden":hidden,"region":region,"heading":tag=="h1" or parent.get("heading",False),"paragraph":None}
        if tag=="p" and not hidden and region is not None:
            frame["paragraph"]=[];region["paragraphs"].append(frame["paragraph"])
        else: frame["paragraph"]=parent.get("paragraph")
        if tag=="meta":
            k=(a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            value=a.get("content") or ""
            if k in {"article:published_time","datepublished","publication_date","pubdate","publishdate","dc.date.issued","dcterms.issued","og:published_time","date_published"}: self.meta.append((value,"publication_metadata"))
            if k=="og:url": self.canon.append(value)
            if k=="og:type": self.og.append(value.lower())
        if tag=="link" and "canonical" in (a.get("rel") or "").lower().split(): self.canon.append(a.get("href") or "")
        if tag=="script" and a.get("type")=="application/ld+json": self.script=[]
        if not hidden and region is not None:
            if tag in BLOCK: region["parts"].append("\n")
            if tag=="time" and (a.get("itemprop")=="datePublished" or "pubdate" in a):
                region["dates"].append((a.get("datetime") or "","time_publication"))
        if tag not in VOID: self.stack.append(frame)
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID: self.handle_endtag(tag)
    def handle_endtag(self,tag):
        if tag=="script" and self.script is not None:
            try: self.ld.append(json.loads("".join(self.script)))
            except (ValueError,RecursionError): pass
            self.script=None
        i=next((i for i in range(len(self.stack)-1,-1,-1) if self.stack[i]["tag"]==tag),None)
        if i is None: return
        frame=self.stack[i];del self.stack[i:]
        if not frame["hidden"] and frame["region"] is not None and tag in BLOCK: frame["region"]["parts"].append("\n")
    def handle_data(self,data):
        if self.script is not None: self.script.append(data)
        if not self.stack: return
        f=self.stack[-1]
        if f["hidden"]: return
        if f["heading"]: self.h1.append(data)
        if f["region"] is not None: f["region"]["parts"].append(data)
        if f["paragraph"] is not None: f["paragraph"].append(data)

def ld_nodes(obj,depth=0):
    if depth>8: return
    if isinstance(obj,list):
        for x in obj[:100]: yield from ld_nodes(x,depth+1)
    elif isinstance(obj,dict):
        yield obj
        if "@graph" in obj: yield from ld_nodes(obj["@graph"],depth+1)
        if "mainEntity" in obj: yield from ld_nodes(obj["mainEntity"],depth+1)

def identities(node):
    out=[]
    for k in ("url","@id","mainEntityOfPage"):
        v=node.get(k)
        if isinstance(v,dict): v=v.get("@id") or v.get("url")
        if isinstance(v,str): out.append(v)
    return out

def article_records(url,html):
    """Fail closed on listings, conflicting dates or insufficient isolated prose.
    Returns records and granular private diagnostics. No feed date as proof.
    """
    diag={"page_type":"unknown","issues":[],"date_candidates":[],"body_chars":0}
    if listing_url(url):
        diag["page_type"]="listing";diag["issues"].append("listing_url");return [],diag
    p=ArticleHTML();p.feed(html)
    if any(not same_article(url,urljoin(url,c)) for c in p.canon if c):
        diag["issues"].append("canonical_identity_conflict");return [],diag
    nodes=[n for x in p.ld for n in ld_nodes(x)]
    matched=[]; unidentified=[]
    for n in nodes:
        types=n.get("@type",[])
        types=[types] if isinstance(types,str) else types if isinstance(types,list) else []
        if any(t in {"CollectionPage","ItemList","SearchResultsPage"} for t in types):
            if not identities(n) or any(same_article(url,urljoin(url,i)) for i in identities(n)): p.listing_schema=True
        if not any(t in ARTICLE_TYPES for t in types): continue
        ids=identities(n)
        if ids and all(same_article(url,urljoin(url,i)) for i in ids): matched.append(n)
        elif not ids: unidentified.append(n)
        else:
            diag["issues"].append("unrelated_json_ld_article_ignored")
    if p.listing_schema or p.article_count>1 and not matched:
        diag["page_type"]="listing";diag["issues"].append("listing_structure");return [],diag
    # An unidentified JSON-LD node alone cannot establish page identity.
    if not matched and len(unidentified)==1 and p.article_count==1 and p.canon: matched=unidentified
    # Prefer explicit body or article over broad main container. Never use
    # whole page text; main fallback requires article metadata identity.
    regions=sorted(p.regions,key=lambda r:({"explicit_body":3,"article":2,"main":1}[r["kind"]],sum(len(x) for x in r["parts"])),reverse=True)
    region=next((r for r in regions if r["kind"]!="main" or matched or ("article" in p.og and p.canon)),None)
    if region is None:
        diag["issues"].append("article_body_not_isolated");return [],diag
    if not (matched or p.article_count==1 or "article" in p.og and p.canon):
        diag["issues"].append("article_identity_unverified");return [],diag
    body="\n".join(norm(x) for x in "".join(region["parts"]).splitlines() if norm(x))
    paragraphs=[norm("".join(x)) for x in region["paragraphs"]]
    # Reject headline/card collections; require meaningful prose in isolated body.
    if len(body)<240 or sum(len(x) for x in paragraphs if len(x)>=80)<200:
        diag["issues"].append("insufficient_article_prose");diag["body_chars"]=len(body);return [],diag
    diag["page_type"]="article";diag["body_kind"]=region["kind"];diag["body_chars"]=len(body)
    candidates=list(p.meta)+list(region["dates"])
    # Article header may sit outside explicit body; only use marked publication
    # times from the article region, not arbitrary dates or dateModified.
    for r in p.regions:
        if r["kind"]=="article" and r is not region: candidates.extend(r["dates"])
    for n in matched:
        if isinstance(n.get("datePublished"),str): candidates.append((n["datePublished"],"json_ld_publication"))
    if not candidates:
        # Only a labeled publication date in the first isolated article lines.
        for line in body.splitlines()[:6]:
            m=re.match(r"^(?:published(?: on)?|posted(?: on)?)\s*:?\s*(.+)$",line,re.I)
            if m and parse_date(m.group(1)): candidates.append((m.group(1),"visible_date_heading"))
    valid=[]
    for quote,origin in candidates:
        d=parse_date(quote) if isinstance(quote,str) else None
        if d:
            valid.append((d,quote,origin))
            diag["date_candidates"].append({"date":d.isoformat(),"origin":origin,"quote":quote[:120]})
    if not valid:
        diag["issues"].append("article_publication_date_missing");return [],diag
    if len({x[0] for x in valid})!=1:
        diag["issues"].append("article_publication_date_conflict");return [],diag
    d,quote,origin=sorted(valid,key=lambda x:{"json_ld_publication":0,"publication_metadata":1,"time_publication":2,"visible_date_heading":3}[x[2]])[0]
    title=norm(" ".join(p.h1))
    if not title:
        title=next((norm(n["headline"]) for n in matched if isinstance(n.get("headline"),str)),"")
    # Bound evidence to 12k article characters; retain source title and explicit
    # publication quote, with provenance separate from article prose.
    text="\n".join(x for x in (title,quote,body[:12000]) if x)
    eid=hashlib.sha256((url+"\n"+d.isoformat()+"\n"+text).encode()).hexdigest()[:24]
    diag["selected_date"]=d.isoformat();diag["selected_origin"]=origin
    return [{"evidence_id":eid,"source_url":url,"published_at":d.isoformat(),"date_quote":quote,"date_origin":origin,"text":text,"article_verified":True,"article_body_chars":len(body),"article_body_kind":region["kind"]}],diag

def engineering_record_valid(record):
    return record.get("article_verified") is True and not listing_url(record["source_url"]) and record.get("article_body_chars",0)>=240

def prioritize_feed(rows,start,end):
    # Exact URL association; conflicting feed dates are hints only, never
    # promoted to publication proof. Prefer in-window dates; unknown last.
    unique={}
    for row in rows:
        u=clean_url(row.get("url",""))
        if not u or listing_url(u): continue
        d=row.get("published_at")
        if d and not str(start)<=d<=str(end): continue
        key=article_key(u)
        if key not in unique or d and not unique[key].get("published_at"): unique[key]={**row,"url":u}
    return sorted(unique.values(),key=lambda r:(bool(r.get("published_at")),r.get("published_at") or ""),reverse=True)
