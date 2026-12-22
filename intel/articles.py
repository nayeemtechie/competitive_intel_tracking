"""Strict engineering article isolation; feed dates are discovery hints only."""
import hashlib
import json
import re
from datetime import date
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit,parse_qsl
from .evidence import norm,parse_date,DATE_RE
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
    if not u: return False
    left,right=article_key(url),article_key(u)
    if left==right: return True
    # Only order-insensitive unique query keys may be equivalent. Repeated
    # parameters, differing values or added keys are not identity aliases.
    if left[:2]!=right[:2]: return False
    a,b=parse_qsl(left[2],keep_blank_values=True),parse_qsl(right[2],keep_blank_values=True)
    return len({k for k,v in a})==len(a) and len({k for k,v in b})==len(b) and sorted(a)==sorted(b)

ARTICLE_TYPES={"Article","BlogPosting","NewsArticle","TechArticle","ScholarlyArticle"}
VOID={"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
SKIP={"nav","footer","aside","script","style","noscript","svg","template","form"}
BLOCK={"p","div","section","article","li","h1","h2","h3","h4","h5","br","pre","blockquote"}
NOISE=re.compile(r"(?:^|[\s_-])(?:related|recommended|recommendations|newsletter|subscribe|sidebar|breadcrumb|pagination|social-share|author-bio|read-next|more-articles|article-card|post-card|blog-card)(?:$|[\s_-])",re.I)

class ArticleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]; self.regions=[]; self.h1=[]; self.meta=[]; self.canon=[]; self.canonical_sources=[]; self.og=[]; self.ld=[]; self.script=None
        self.article_count=0; self.listing_schema=False; self.headings=[]; self.next_article=0; self.structure=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs); parent=self.stack[-1] if self.stack else {}
        hidden=parent.get("hidden",False) or tag in SKIP or bool(NOISE.search((a.get("class") or "")+" "+(a.get("id") or "")))
        region=parent.get("region")
        owner=parent.get("owner")
        if tag=="article" and not hidden:
            self.article_count+=1; self.next_article+=1; owner=self.next_article
        explicit=(a.get("itemprop")=="articleBody" or bool(re.search(r"(?:^|[\s_-])(?:article-body|article-content|post-content|post-body|blog-content|blog-post-content|rich-text)(?:$|[\s_-])",a.get("class") or "",re.I)))
        if not hidden and (explicit or tag=="article" or tag=="main") and (region is None or explicit or tag=="article"):
            region={"kind":"explicit_body" if explicit else tag,"parts":[],"dates":[],"paragraphs":[],"owner":owner,"headings":[],"visible_dates":[],"meta":[],"header_dates":[]}
            self.regions.append(region)
        frame={"tag":tag,"hidden":hidden,"region":region,"owner":owner,"heading":tag=="h1" or parent.get("heading",False),"paragraph":None,"heading_parts":None}
        if tag=="h1" and not hidden:
            frame["heading_parts"]=[]; self.headings.append((owner,frame["heading_parts"]))
            if region is not None: region["headings"].append(frame["heading_parts"])
        else: frame["heading_parts"]=parent.get("heading_parts")
        if len(self.structure)<100 and (tag in {"article","main","h1","time"} or explicit):
            # Structural fixture: allowlisted tag, region flags and counts only.
            self.structure.append({"tag":tag,"hidden":hidden,"explicit_body":explicit,"article_owner":owner,"publication_time":tag=="time" and (a.get("itemprop")=="datePublished" or "pubdate" in a)})
        if tag=="p" and not hidden and region is not None:
            frame["paragraph"]=[];region["paragraphs"].append(frame["paragraph"])
        else: frame["paragraph"]=parent.get("paragraph")
        if tag=="meta":
            k=(a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            value=a.get("content") or ""
            if k in {"article:published_time","datepublished","publication_date","pubdate","publishdate","dc.date.issued","dcterms.issued","og:published_time","date_published"}:
                if any(f["tag"]=="head" for f in self.stack): self.meta.append((value,"publication_metadata"))
                elif not hidden and region is not None: region["meta"].append((value,"publication_metadata"))
            if k=="og:url" and any(f["tag"]=="head" for f in self.stack): self.canon.append(value);self.canonical_sources.append((value,"og:url"))
            if k=="og:type" and any(f["tag"]=="head" for f in self.stack): self.og.append(value.lower())
        if tag=="link" and "canonical" in (a.get("rel") or "").lower().split(): self.canon.append(a.get("href") or "");self.canonical_sources.append((a.get("href") or "","canonical"))
        if tag=="script" and a.get("type")=="application/ld+json": self.script=[]
        if not hidden and region is not None:
            if tag in BLOCK: region["parts"].append("\n")
            # Explicit publication markers only. Accept marked visible text
            # when a datetime/content attribute is absent. Never use modified
            # dates or arbitrary time elements, and retain region ownership.
            marker=(a.get("itemprop") or "").lower()=="datepublished" or tag=="time" and "pubdate" in a
            css=(a.get("class") or "").lower().split()
            marked_class=tag in ("time","span","div","p") and bool(set(css)&{"published-date","publication-date","date-published","publish-date"})
            if tag!="meta" and (marker or marked_class):
                value=a.get("datetime") or a.get("content") or ""
                primary_header=region["kind"]=="main" and self.article_count==0 and len(region["headings"])==1
                if value:
                    item=(value,"time_publication" if tag=="time" else "publication_metadata")
                    region["dates"].append(item)
                    if primary_header: region["header_dates"].append(item)
                elif tag not in VOID:
                    frame["publication_text"]=[]
                    frame["primary_header_marker"]=primary_header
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
        if frame.get("publication_text") is not None and not frame["hidden"] and frame["region"] is not None:
            value=norm("".join(frame["publication_text"]))
            # Only a standalone exact date or explicitly published label;
            # reject compound content and updated/modified text.
            if re.fullmatch(r"(?:Published(?: on)?\s*:?\s*)?"+DATE_RE.pattern,value,re.I):
                item=(value,"visible_date_heading")
                frame["region"]["dates"].append(item)
                if frame.get("primary_header_marker"): frame["region"]["header_dates"].append(item)
        if not frame["hidden"] and frame["region"] is not None and tag in BLOCK: frame["region"]["parts"].append("\n")
    def handle_data(self,data):
        if self.script is not None: self.script.append(data)
        if not self.stack: return
        f=self.stack[-1]
        if f["hidden"]: return
        for frame in self.stack:
            if frame.get("publication_text") is not None: frame["publication_text"].append(data)
        if f["heading"]: self.h1.append(data)
        if f["heading_parts"] is not None: f["heading_parts"].append(data)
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
        diag["canonical_conflict_count"]=sum(bool(c and not same_article(url,urljoin(url,c))) for c in p.canon)
        base=urlsplit(url)
        diag["canonical_conflicts"]=[]
        for value,origin in p.canonical_sources[:8]:
            if not value: continue
            try:
                target=urlsplit(urljoin(url,value))
                if same_article(url,target.geturl()): continue
                diag["canonical_conflicts"].append({"origin":origin,"same_host":target.hostname==base.hostname,
                    "same_path":target.path==base.path,"same_leaf":target.path.rstrip("/").split("/")[-1]==base.path.rstrip("/").split("/")[-1],
                    "query_differs":target.query!=base.query,
                    "target_host":target.hostname if target.hostname and re.fullmatch(r"[a-z0-9.-]{1,253}",target.hostname) else None,
                    "target_scheme":target.scheme if target.scheme in ("https","http") else "other",
                    "query_key_count":len(parse_qsl(target.query,keep_blank_values=True)),
                    "query_keys_fingerprint":hashlib.sha256(json.dumps(sorted(k for k,v in parse_qsl(target.query,keep_blank_values=True))).encode()).hexdigest()[:16],
                    "target_path_fingerprint":hashlib.sha256(target.path.encode()).hexdigest()[:16]})
            except ValueError:
                diag["canonical_conflicts"].append({"origin":origin,"invalid_target":True})
        diag["issues"].append("canonical_identity_conflict");return [],diag
    nodes=[n for x in p.ld for n in ld_nodes(x)]
    matched=[]; unidentified=[]; primary_collection=0; secondary_collection=0; foreign_articles=0
    for n in nodes:
        types=n.get("@type",[])
        types=[types] if isinstance(types,str) else types if isinstance(types,list) else []
        ids=identities(n)
        same=bool(ids) and all(same_article(url,urljoin(url,i)) for i in ids)
        if any(t in {"CollectionPage","ItemList","SearchResultsPage"} for t in types):
            # Anonymous ItemList is commonly related content, not page identity.
            if same and any(t in {"CollectionPage","SearchResultsPage"} for t in types): primary_collection+=1
            else: secondary_collection+=1
        if not any(t in ARTICLE_TYPES for t in types): continue
        if same: matched.append(n)
        elif not ids: unidentified.append(n)
        else: foreign_articles+=1
    if foreign_articles: diag["issues"].append("unrelated_json_ld_article_ignored")
    headings=[(owner,norm("".join(parts))) for owner,parts in p.headings if norm("".join(parts))]
    def region_info(r):
        body="\n".join(norm(x) for x in "".join(r["parts"]).splitlines() if norm(x))
        prose=sum(len(t) for t in (norm("".join(x)) for x in r["paragraphs"]) if len(t)>=80)
        return body,prose
    diag["classification"]={"article_elements":p.article_count,"matched_article_nodes":len(matched),"unidentified_article_nodes":len(unidentified),"foreign_article_nodes":foreign_articles,"primary_collection_nodes":primary_collection,"secondary_collection_nodes":secondary_collection,"canonical_count":len(p.canon),"og_article": "article" in p.og,"h1_count":len(headings)}
    diag["structural_fixture"]={"nodes":p.structure,"regions":[{"kind":r["kind"],"article_owner":r["owner"],"body_chars":len(region_info(r)[0]),"prose_chars":region_info(r)[1],"publication_markers":len(r["dates"])+len(r["meta"]),"h1_count":len(r["headings"])} for r in p.regions[:30]]}
    if primary_collection and not matched:
        diag["page_type"]="listing";diag["issues"].append("listing_structure");return [],diag
    # Head metadata is page-scoped only if canonical agrees with fetched URL.
    # A unique substantive region plus a unique primary H1 and canonical URL
    # can identify an article even with secondary cards/anonymous collections.
    candidates_regions=[]
    for region in p.regions:
        body,prose=region_info(region)
        if len(body)<240: continue
        # Some article renderers use divs rather than paragraph tags. Only
        # permit substantive lines inside a uniquely identified article body.
        if prose<200 and region["kind"] in ("article","explicit_body") and p.article_count==1 and p.canon and (matched or "article" in p.og):
            long_lines=[line for line in body.splitlines() if len(line)>=100 and len(line.split())>=15]
            if len(long_lines)>=3: prose=sum(map(len,long_lines))
        if prose<200: continue
        if region["kind"]=="main" and (p.article_count or not (matched or "article" in p.og and p.canon or p.canon and p.meta and len(headings)==1)): continue
        owned=[t for owner,t in headings if owner==region["owner"]]
        if len(owned)==1: title=owned[0]
        elif len(headings)==1: title=headings[0][1]
        else: title=""
        names=[norm(n["headline"]) for n in matched if isinstance(n.get("headline"),str)]
        if title and names and not any(title.casefold()==n.casefold() for n in names): continue
        if not title and len(set(names))==1: title=names[0]
        if not title: continue
        if not (matched or p.canon and (region["kind"]=="explicit_body" or region["kind"]=="article" or "article" in p.og or region["kind"]=="main" and p.meta and len(headings)==1)):
            continue
        candidates_regions.append((region,body,prose,title))
    # Prefer a specific isolated body over its own containing article.
    explicit=[x for x in candidates_regions if x[0]["kind"]=="explicit_body"]
    if explicit:
        owners={x[0]["owner"] for x in explicit}
        candidates_regions=[x for x in candidates_regions if x[0]["kind"]=="explicit_body" or x[0]["owner"] not in owners]
    if len(candidates_regions)!=1:
        if not candidates_regions and p.article_count==1 and any(len(region_info(r)[0])<240 for r in p.regions):
            diag["issues"].append("insufficient_article_prose")
        elif p.article_count>1 or secondary_collection:
            diag["page_type"]="listing" if not candidates_regions else "ambiguous"
            diag["issues"].append("listing_structure" if not candidates_regions else "ambiguous_primary_article")
        else: diag["issues"].append("article_identity_unverified")
        return [],diag
    region,body,prose,title=candidates_regions[0]
    # Anonymous article schema is usable only with unique primary body,
    # matching canonical and matching explicit headline.
    if not matched and len(unidentified)==1 and p.canon and isinstance(unidentified[0].get("headline"),str) and norm(unidentified[0]["headline"]).casefold()==title.casefold():
        matched=unidentified
    diag["page_type"]="article";diag["body_kind"]=region["kind"];diag["body_chars"]=len(body)
    diag["classification"]["selected_article_owner"]=region["owner"]
    diag["classification"]["primary_prose_chars"]=prose
    candidates=list(p.meta) if p.canon or matched else []
    candidates+=list(region["dates"])+list(region["meta"])
    # Only the selected region's own article header, never sibling articles.
    if region["owner"] is not None:
        for other in p.regions:
            if other is not region and other["kind"]=="article" and other["owner"]==region["owner"]:
                candidates+=other["dates"]+other["meta"]
    # Some renderers place a marked publication date with the unique
    # primary heading in main, outside the single article-body region.
    # Never use sibling article dates or unmarked page dates.
    if region["kind"]!="main" and p.article_count==1 and len(headings)==1 and p.canon and "article" in p.og:
        main_headers=[r for r in p.regions if r["kind"]=="main" and r["owner"] is None and len(r["headings"])==1 and norm("".join(r["headings"][0]))==title and region_info(r)[1]<200]
        if len(main_headers)==1:
            candidates+=main_headers[0]["header_dates"]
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
    # title belongs to the selected primary region, not all H1 elements.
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
