import json
from intel.spans import evidence_spans

def mock_review(data):
    # Plumbing mock only: no claim of semantic verification.
    f=data["finding"]
    spans=data.get("evidence_spans")
    if spans is None:
        spans=evidence_spans({"evidence_id":f.get("evidence_id","e0f00155a4e92cfb6c79a4ad"),"source_url":f.get("source_url",""),"published_at":f["published_at"],"text":data["source_text"]})
    return json.dumps({"accept":True,"claims":[{"field":k,"claim":f[k],"status":"supported","evidence_span_ids":[s["id"] for s in spans[:16]],"reason":"source_support"} for k in ("title","summary","architecture","owner_value","maturity")]})
