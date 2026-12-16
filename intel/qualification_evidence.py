"""Source-bound semantic screening. Rules can hold, never qualify a finding."""
import json
import re
from pathlib import Path

SCOPE_FILE=Path(__file__).resolve().parents[1]/"config/qualification_scope.json"
# Release notes often document changes in the simple present. Match explicit
# transition/change language, including maintenance and engineering reports.
EVENT=re.compile(r"\b(?:introduc(?:e[ds]?|ing)|launch(?:es|ed|ing)?|announc(?:e[ds]?|ing)|releas(?:e[ds]?|ing)|"
                 r"roll(?:ed|ing) out|now (?:supports?|serves?|serving|available|offers?|accepts?|includes?|provides?)|"
                 r"new (?:[a-z-]+ ){0,2}(?:feature|capability|page|version|integration|endpoint|api|sdk|model|release|tool|option|method|renderer|workflow)|"
                 r"updat(?:e[ds]?|ing)|upgrad(?:e[ds]?|ing)|fixes|fixed (?:a|an|the|issues?|bugs?|errors?|defects?)|rais(?:es|ed) the minimum|"
                 r"adds?|added|removes?|removed|(?:have|has|were|was) (?:moved|relocated)|"
                 r"improv(?:ed|ements?)|enhanc(?:ed|ements?)|rewrit(?:e|es|ing)|rewrote|"
                 r"implemented|deployed|migrated|built|conducted (?:an? )?(?:experiment|study|evaluation)|replaced|we (?:propose|tested|ran|measured|evaluated)|"
                 r"joint testing|achieved a [\d.]+%|beta|general availability)\b|\b\d+\.\d+\.\d+\s*:",re.I)
HYPOTHETICAL=re.compile(r"\b(?:for example|hypothetically|imagine that|suppose that|could potentially)\b",re.I)
# A concrete conflicting domain is required; these are not general keyword
# allowlists. Other candidates still undergo both semantic reviews.
CREATIVE=re.compile(r"\b(?:image (?:model|generation|editing)|edit(?:ing)? (?:individual )?(?:parts|elements) of an image|layered svg|image layers|visual quality|product shots)\b",re.I)
GOVERNMENT=re.compile(r"\b(?:government agencies|sovereign AI|public sector|defen[cs]e agencies)\b",re.I)
SEARCH_SCOPE=re.compile(r"\b(?:product (?:search|discovery)|search (?:results|ranking|relevance|components|queries|engine|for commerce)|"
                        r"ranking|retrieval|query understanding|recommendation(?:s| engine)?|semantic search|site search|"
                        r"merchandising rules|catalog search|visual search|image search)\b",re.I)
PERSONAL_SCOPE=re.compile(r"\b(?:personaliz(?:ation|ed)|personalisation|a/b test|experimentation|customer journey|"
                          r"customer segmentation|audience targeting|recommendations?|campaign (?:orchestration|automation|personalization)|"
                          r"customer engagement|marketing cloud)\b",re.I)

def change_signal(text):
    if HYPOTHETICAL.search(text): return False
    for m in EVENT.finditer(text):
        prefix=text[max(0,m.start()-35):m.start()]
        if not re.search(r"\b(?:not|never|without|no plans? to|may|might|could)\s+(?:yet\s+|been\s+|be\s+|to\s+|have\s+)?$",prefix,re.I):
            return True
    return False

def profile(f,config):
    # Scope profiles identify monitored products, not excluded names.
    # Only product-specific monitoring needs an exact identity constraint.
    configured=config.get("qualification_scope_profiles")
    if configured is None:
        configured=json.loads(SCOPE_FILE.read_text())
    return configured.get(f["company"],{}).get(f["segment"],{})

def literal_alias(text,aliases):
    return any(re.search(r"(?<!\w)"+re.escape(alias)+r"(?!\w)",text,re.I) for alias in aliases)

def gate(f,config):
    """Return reason and examined literal evidence IDs or None.

    Lack of explicit change evidence is insufficient novelty, not proof that
    the capability is old. Scope/identity failures remain private for review.
    No labels, development IDs, vendor-name exclusions, external retrieval,
    or first-round model verdicts are used in deciding the gate.
    """
    spans={s["id"]:s["text"] for s in f["verified_evidence_spans"]}
    changes=[c for c in f["verified_claims"] if c["kind"]=="change"]
    products=[c for c in f["verified_claims"] if c["kind"]=="product"]
    def ids(claims):
        return list(dict.fromkeys(s for c in claims for s in c["span_ids"] if s in spans))
    change_ids=ids(changes)
    examined=ids(changes+products)
    def failure(axis,kind,reason,used):
        return {"axis":axis,"kind":kind,"reason":reason,"examined_span_ids":used}
    aliases=profile(f,config).get("monitored_product_aliases",[])
    if aliases:
        # A product heading alone establishes identity only for that product.
        # A different product needs explicit integration/ownership evidence
        # within a cited change passage, not a parent-company name or URL.
        identity=any(c["text"].strip().casefold() in {a.casefold() for a in aliases} and any(literal_alias(spans[s],aliases) for s in c["span_ids"] if s in spans) for c in products)
        def linked(text):
            for alias in aliases:
                name=re.escape(alias)
                # Direct relationship, not co-occurrence with a generic verb.
                for match in re.finditer(r"\b(?:integrat(?:es|ed|ion) with|connects? to|supports?|available (?:in|for)|feature (?:in|for)|within)\s+"+name+r"(?!\w)|(?<!\w)"+name+r"\s+(?:integration|connector|now supports|now includes)",text,re.I):
                    if not re.search(r"\b(?:not|never|without|no|doesn't|isn't)\s+(?:yet\s+|currently\s+)?$",text[max(0,match.start()-30):match.start()],re.I):
                        return True
            return False
        integration=any(linked(spans[s]) for s in change_ids)
        if not (identity or integration):
            return failure("attribution","wrong_attribution","source_product_identity_insufficient",examined)
    body=" ".join(spans[s] for s in change_ids)
    if any(p.search(body) for p in (CREATIVE,GOVERNMENT)):
        segment=f["segment"]
        scope=SEARCH_SCOPE if segment=="Search & Discovery" else PERSONAL_SCOPE if segment=="Content Personalization" else None
        if scope and not scope.search(body):
            return failure("relevance","unrelated","source_scope_link_insufficient",change_ids)
    if not any(change_signal(spans[s]) for s in change_ids):
        return failure("novelty","insufficient_novelty","source_change_signal_insufficient",change_ids)
    return None
