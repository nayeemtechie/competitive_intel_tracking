"""Engineering source scope and shared, evidence-derived technology taxonomy."""
import re
from urllib.parse import urlsplit,unquote

ENGINEERING_SEGMENTS=("Retail & Marketplace Engineering","Adjacent Commerce Engineering")
SEGMENTS=("Search & Discovery","Content Personalization",*ENGINEERING_SEGMENTS)
TAXONOMY={
    "Search & Retrieval":r"\b(?:search|retrieval|rerank(?:ing)?|query understanding|semantic ranking|vector search|relevance)\b",
    "Recommendations & Personalization":r"\b(?:recommend(?:ation|ations|er|ers)|personaliz(?:ation|ed)|personalisation|user embeddings|affinity)\b",
    "Agentic Commerce & Tool Interoperability":r"\b(?:webmcp|model context protocol|agentic commerce|ai shopping agents?|storefront tools?|checkout tools?|agent.to.commerce|agent interoperability)\b|\bMCP\b",
    "Generative & Agentic AI":r"\b(?:generative ai|genai|llms?|(?:large |multilingual )?language models?|agentic|rag|retrieval.augmented|ai agents?|shopping assistant|multimodal ai|webmcp|model context protocol|ai shopping agents?)\b",
    "Catalog Intelligence":r"\b(?:catalog(?:ue)?|product attributes?|taxonomy|product enrichment|attribute extraction|product metadata|product option standardization|option mining|product variants?|standard product taxonomy)\b",
    "ML Systems & Infrastructure":r"\b(?:machine learning|ml systems?|feature stores?|model serving|inference|training pipeline|model deployment|embeddings?|neural networks?|inference engine|tree ensembles?|predicate evaluations?|bitmask intersections?)\b",
    "Experimentation & Evaluation":r"\b(?:experimentation|a/b test(?:ing|s)?|evaluation|causal inference|offline metrics|online metrics)\b",
    "Commerce Architecture":r"\b(?:ecommerce|e-commerce|commerce|retail|grocery|marketplace|merchants?|checkout|shopping|product discovery|inventory|fulfillment|fulfilment|event.driven|data pipeline|apis?)\b",
}
def technology_topics(text):
    return [name for name,pattern in TAXONOMY.items() if re.search(pattern,text,re.I)]

def engineering_relevant(text):
    # Broad candidate filter, not a semantic truth check. Generic API or
    # infrastructure words alone must not qualify unrelated engineering posts.
    tags=set(technology_topics(text))
    core=tags-{"Commerce Architecture","Experimentation & Evaluation"}
    commerce=bool(re.search(r"\b(?:ecommerce|e-commerce|commerce|retail|grocery|marketplace|merchants?|shopping|shoppers?|customers?|catalog(?:ue)?|product discovery|recommendations?|personalization|ranking|search relevance|product search|retail search|commerce search|shopify search|storefronts?|checkout|delivery estimates?|delivery dates?)\b",text,re.I))
    ai=bool(tags&{"Generative & Agentic AI","ML Systems & Infrastructure"})
    agent_tools=bool(re.search(r"\b(?:webmcp|model context protocol|agentic commerce|ai shopping agents?)\b",text,re.I) or re.search(r"\bMCP\b",text) and re.search(r"\b(?:agents?|tools?|protocol|llms?|storefronts?|checkout)\b",text,re.I))
    return bool(agent_tools or core and (commerce or ai) or commerce and "Experimentation & Evaluation" in tags)

def medium_scope(url,publications):
    """Shared host must match an exact configured publication path.
    Reject encoded path separators, dot segments, backslashes and user pages.
    Only the publication feed and its own article URLs are allowed.
    """
    try:
        p=urlsplit(url)
        if p.hostname!="medium.com": return True
        if not publications: return False
        if "%" in p.path or "\\" in p.path: return False
        parts=p.path.strip("/").split("/")
        if any(x in (".","..","") for x in parts): return False
        if len(parts)==2 and parts[0]=="feed": return parts[1] in publications
        return len(parts)==2 and parts[0] in publications and parts[1] not in {"about","followers","following","archive","tagged","latest"}
    except (ValueError,TypeError): return False

def source_policy(vendor):
    return {s["publication"] for s in vendor["sources"] if s.get("publication")}

def engineering_article(url):
    p=urlsplit(url);path=p.path.lower().rstrip("/")
    if p.hostname=="careersatdoordash.com":
        return path.startswith("/engineering-blog/") and len(path.split("/"))>=3
    if p.hostname=="www.aboutwayfair.com":
        return path.startswith("/careers/tech-blog/") and len(path.split("/"))>=4
    return False

ENGINEERING_EXTRACTION="""For engineering organizations, extract dated documented implementations, experiments, design decisions or technical improvements relevant to commerce, search, recommendations, catalog intelligence, AI/ML systems or evaluation. Do not require a commercial product launch: kind product may be an exact named system, feature or technical initiative in a cited span. Kind change describes the documented implementation or experiment; architecture describes actual mechanisms and trade-offs. Distinguish experiments from production deployments. Do not infer commercial availability from article publication. Ignore job ads, company culture, generic corporate news and unrelated infrastructure. WebMCP, Model Context Protocol, agentic commerce, storefront/checkout tools and agent interoperability are relevant. Operational throughput or sales statistics alone are not technical developments; require a documented implementation or design change. Include only relevant developments. Potential business value must be qualified and grounded in the source."""
