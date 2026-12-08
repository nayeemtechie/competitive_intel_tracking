"""Conservative evidence-anchored near-duplicate recognition (no LLM calls)."""
import hashlib
import json
import re

STOP=set("a an the and or to of in on for with by from as is are was were be been being that this these those it its using use used across through into at can could may potentially new system built introduced called shopify".split())
def tokens(text):
    # Lightweight suffix normalization only, not unrestricted semantic similarity.
    return {re.sub(r"(?:ing|ed|s)$","",w) if len(w)>5 else w for w in re.findall(r"[a-z0-9]+",text.casefold()) if w not in STOP}
def overlap(a,b):
    x,y=tokens(a),tokens(b)
    return len(x&y)/max(1,min(len(x),len(y)))
def anchors(f):
    return [c for c in f["verified_claims"] if c["kind"]=="change"]
def overlapping_developments(a,b):
    if any(a.get(k)!=b.get(k) for k in ("company","segment","evidence_id","source_url","published_at")): return False
    if a["title"].casefold()!=b["title"].casefold(): return False
    x,y=anchors(a),anchors(b)
    def shared(c,d):
        if c["claim_id"]==d["claim_id"]: return True
        ids=set(c["span_ids"])&set(d["span_ids"])
        return bool(ids) and overlap(c["text"],d["text"])>=0.40 and len(tokens(c["text"])&tokens(d["text"]))>=4
    # Require coverage of both sets of change anchors, not just one common
    # generic statement. A distinct change with no match blocks consolidation.
    return bool(x and y) and all(any(shared(c,d) for d in y) for c in x) and all(any(shared(c,d) for c in x) for d in y)
def development_id(f):
    data=[f.get(k) for k in ("company","segment","source_url","published_at","evidence_id","title")]+[sorted(c["claim_id"] for c in anchors(f))]
    return "d"+hashlib.sha256(json.dumps(data,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()[:24]
