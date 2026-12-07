"""Pipeline plumbing mock; not a semantic judge."""
import json
def mock_facts(data):
    if "claims" in data:
        return json.dumps({"decisions":[{"claim_id":c["claim_id"],"accepted":True,"reason":"supported"} for c in data["claims"]]})
    groups=[]
    for record in data["evidence"]:
        spans=record["spans"]
        product=next((s for s in spans if any(x in s["text"] for x in ("NeuralSearch Presets","Conversational Product Discovery","Release 2025-01","AI Product Insights Agent","iOS Target 5.1.0"))),spans[0])
        body=" ".join(s["text"] for s in spans)[:300]
        groups.append({"evidence_id":record["evidence_id"],"claims":[{"kind":"product","text":product["text"],"span_ids":[product["id"]]},{"kind":"change","text":body,"span_ids":[s["id"] for s in spans[:8]]}]})
    return json.dumps({"findings":groups[:5]})
