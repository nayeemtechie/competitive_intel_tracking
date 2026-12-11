"""Conservative recovery of incomplete atomic claim groups."""
import re
from .evidence import norm

def missing_kinds(claims):
    return [k for k in ("product","change") if not any(c["kind"]==k for c in claims)]

def merge_partial(eid,claims,partial):
    def products(cs): return {c["text"].casefold() for c in cs if c["kind"]=="product"}
    def changes(cs): return {c["claim_id"] for c in cs if c["kind"]=="change"}
    def refs(cs,kind):
        return {s for c in cs if c["kind"]==kind for s in c["span_ids"]}
    matches=[]
    for old_eid,old,rejected in partial:
        if old_eid!=eid: continue
        p,q=products(old),products(claims)
        if len(p)>1 or len(q)>1 or p and q and p!=q: continue
        exact=bool(changes(old)&changes(claims))
        rejected_refs={s for d in rejected if isinstance(d.get("claim"),dict) and d["claim"].get("kind")=="change" for s in d["claim"].get("span_ids",[]) if isinstance(s,str)}
        missing_change=bool(p and p==q and not changes(old) and changes(claims) and refs(claims,"change")&rejected_refs)
        if exact or missing_change: matches.append(old)
    if len(matches)!=1: return None
    old=matches[0]
    old_products=[c for c in old if c["kind"]=="product"]
    combined=list({c["claim_id"]:c for c in old+[c for c in claims if c["kind"]!="product" or not old_products]}.values())
    if len(combined)>16 or missing_kinds(combined) or sum(c["kind"]=="product" for c in combined)!=1: return None
    return combined

def extractive_enum_split(raw,valid,spans):
    """Narrow extractive fallback; every output candidate requires review.

    Requires a literal release heading, complete enumeration and adjacent
    source descriptions, unique identity, and corroborating claim references.
    """
    if not isinstance(raw,dict) or raw.get("kind")!="change": return []
    text,ids=raw.get("text"),raw.get("span_ids")
    if not isinstance(text,str) or not isinstance(ids,list) or not 9<=len(ids)<=32 or any(not isinstance(s,str) or s not in spans for s in ids) or len(set(ids))!=len(ids): return []
    products=[c for c in valid if c["kind"]=="product"]
    if len(products)!=1: return []
    product=products[0]["text"]
    m=re.fullmatch(r"(?:Introduced|Launched|Released)\s+(?:(\d+|two|three|four|five|six|seven|eight)\s+)?"+re.escape(product)+r":\s*(.+?)(?:\s+for\s+.+)?\.?",norm(text),re.I)
    if not m: return []
    labels=[norm(x.strip()).rstrip(".") for x in re.split(r",\s*|\s+and\s+",m.group(2)) if x.strip()]
    if not 2<=len(labels)<=8 or len(set(x.casefold() for x in labels))!=len(labels): return []
    numbers={"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8}
    if m.group(1) and (int(m.group(1)) if m.group(1).isdigit() else numbers[m.group(1).lower()])!=len(labels): return []
    ordered=list(spans.values())
    headings=[s for s in ordered if re.fullmatch(r"(?:Introducing|Announcing|Launching|Releasing)\s+"+re.escape(product),norm(s["text"]),re.I)]
    if not headings or len({norm(s["text"]).casefold() for s in headings})!=1: return []
    heading=headings[-1]
    corroboration=next((c["span_ids"] for c in valid if c["kind"] in ("availability","capability") and 1<=len(set([heading["id"]]+c["span_ids"]))<=8),None)
    if corroboration is None: return []
    out=[{"kind":"change","text":norm(heading["text"]),"span_ids":list(dict.fromkeys([heading["id"]]+corroboration))}]
    for label in labels:
        matches=[i for i,s in enumerate(ordered) if s["id"] in ids and norm(s["text"]).casefold()==label.casefold()]
        if len(matches)!=1 or matches[0]+1>=len(ordered): return []
        i=matches[0];head,desc=ordered[i],ordered[i+1]
        description=norm(desc["text"])
        if len(description)<30 or description.casefold() in {x.casefold() for x in labels}: return []
        statement=norm(head["text"])+": "+description
        if len(statement)>300: return []
        out.append({"kind":"capability","text":statement,"span_ids":[head["id"],desc["id"]]})
    return out
