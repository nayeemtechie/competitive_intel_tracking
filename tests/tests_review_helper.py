import json
def mock_review(data):
    # Simulated reviewer for plumbing tests only, not proof of semantic entailment.
    f=data["finding"]
    source=data["source_text"]
    return json.dumps({"accept":True,"claims":[{"field":k,"claim":f[k],"status":"supported","quote":data["publication_date_evidence"] if k=="published_at" else source[:30],"reason":"source_support"} for k in ("title","summary","architecture","owner_value","maturity","published_at")]})
