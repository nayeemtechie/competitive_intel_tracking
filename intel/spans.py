"""Deterministic contiguous evidence spans, scoped to one exact source record."""
import hashlib
import re
import json

def evidence_spans(record):
    text=record["text"]
    identity=json.dumps([record["evidence_id"],record.get("source_url",""),record["published_at"],text],ensure_ascii=False,separators=(",",":"))
    prefix=hashlib.sha256(identity.encode()).hexdigest()[:16]
    spans=[]
    # Preserve original offsets. Paragraph/line boundaries fit release notes and
    # bullet lists. Split very long lines at whitespace without deleting content.
    for match in re.finditer(r"[^\n]+",text):
        start,end=match.span()
        while start<end:
            stop=min(start+600,end)
            if stop<end:
                boundary=text.rfind(" ",start+1,stop)
                if boundary>start: stop=boundary+1
            a,b=start,stop
            while a<b and text[a].isspace(): a+=1
            while b>a and text[b-1].isspace(): b-=1
            if a<b:
                spans.append({"id":f"s{prefix}_{len(spans)+1:02d}","start":a,"end":b,"text":text[a:b]})
            start=stop
    return spans
