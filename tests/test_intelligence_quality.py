import json
import unittest
from datetime import date
from intel.consolidation import overlapping_developments, development_id
from intel.engineering import engineering_relevant, technology_topics, ENGINEERING_SEGMENTS
from intel.facts import research_facts, claim_metrics
from intel.spans import evidence_spans

# Claim wording and span IDs from actual artifact 16186850488.
# Reduced comparison fixtures retain original IDs; integration extraction
# fixtures use regenerated IDs for their reduced source text.
def c(cid,kind,text,ids):
    return {"claim_id":cid,"kind":kind,"text":text,"span_ids":ids}
def finding(claims,title="Shopify Catalog",eid="dda18dc088cdeedd2c1f9ce3",url="https://shopify.engineering/option-standardization"):
    return {"company":"Shopify Engineering","segment":ENGINEERING_SEGMENTS[1],"title":title,"evidence_id":eid,"source_url":url,"published_at":"2026-12-04","verified_claims":claims}
P=c("c2601b1188795fbf746899690","product","Shopify Catalog",["s9adfc45a3e6c69c2_03"])
A=c("c279da8c9405daa393bd2c732","change","Shopify Catalog introduced a system to standardize product options across merchants using a shared vocabulary extended via an LLM-based build and review pipeline",["s9adfc45a3e6c69c2_12","s9adfc45a3e6c69c2_41","s9adfc45a3e6c69c2_49"])
B=c("c7ca58499fadd6f7e03c4fc30","change","An LLM component called Option Mining recovers product variant choices missing from option fields by analyzing descriptions and metafields to add missing variant distinctions within product groups",["s9adfc45a3e6c69c2_50","s9adfc45a3e6c69c2_54"])
C=c("cdddeb903f9469cd231f737cf","change","Shopify built a system to extend the Standard Product Taxonomy vocabulary to standardize product options across stores using LLM-based mappings connecting merchant option names and values to shared concepts.",["s9adfc45a3e6c69c2_12","s9adfc45a3e6c69c2_13"])
D=c("cfa54aa39962368df43198dd6","change","A new step called Option Mining recovers missing product option choices from listings lacking explicit option fields by comparing text and metadata using LLMs to find distinguishing properties (e.g. color in metafields).",["s9adfc45a3e6c69c2_50","s9adfc45a3e6c69c2_51","s9adfc45a3e6c69c2_52","s9adfc45a3e6c69c2_53","s9adfc45a3e6c69c2_54"])
ARCH=c("c03ba2e0dedc43046a0f099a5","architecture","Standardization divides into two jobs: building and reviewing shared meanings, then applying those mappings to product variants using category and attribute context",["s9adfc45a3e6c69c2_12","s9adfc45a3e6c69c2_49"])
TREE=c("cf79a4152931ae1f819c49cdf","change","Shopify built TreeWalker, a Rust-based inference engine for tree ensembles that shares decisions on fixed features and reuses repeated tests across trees to accelerate delivery date predictions.",["s7c3b343f554b0ca7_08"])
WEB="In August, Shopify shipped WebMCP tools to every Liquid storefront, with the latest Hydrogen storefronts following. In September, we quickly followed that with Checkout WebMCP, so agents can take a buyer through checkout in co-browsing mode, with the buyer confirming the order."
def record(eid,slug,text):
    return {"evidence_id":eid,"source_url":"https://shopify.engineering/"+slug,"published_at":"2026-12-04","date_quote":"2026-12-04","date_origin":"publication_metadata","text":text,"article_verified":True,"article_body_chars":max(300,len(text))}
def raw(r,kind,txt,anchor):
    return {"kind":kind,"text":txt,"span_ids":[next(s["id"] for s in evidence_spans(r) if anchor in s["text"])]}
def group(r,*cs): return {"evidence_id":r["evidence_id"],"claims":list(cs)}
def execute(records,outputs,rejected_kinds=()):
    calls=[]
    def ask(system,prompt,cfg):
        data=json.loads(prompt);calls.append((cfg["usage_kind"],data))
        if "claims" in data:
            return json.dumps({"decisions":[{"claim_id":x["claim_id"],"accepted":x["kind"] not in rejected_kinds,"reason":"unsupported" if x["kind"] in rejected_kinds else "supported"} for x in data["claims"]]})
        groups=outputs.pop(0)
        return json.dumps({"results":[{"evidence_id":eid,"status":"findings_extracted","reason_code":"none","reason":"","span_ids":[],"findings":[g for g in groups if g["evidence_id"]==eid]} for eid in dict.fromkeys(g["evidence_id"] for g in groups)]})
    f,e=research_facts("Shopify Engineering",ENGINEERING_SEGMENTS[1],records,date(2026,12,1),date(2026,12,7),{},ask)
    return f,e,calls
class IntelligenceQualityTests(unittest.TestCase):
    def test_actual_catalog_overlap(self):
        self.assertTrue(overlapping_developments(finding([P,A,B,ARCH]),finding([P,C,D])))
    def test_distinct_changes_and_cross_article(self):
        self.assertFalse(overlapping_developments(finding([P,A]),finding([P,B])))
        self.assertFalse(overlapping_developments(finding([P,A]),finding([P,A],eid="other")))
        self.assertFalse(overlapping_developments(finding([P,A,B]),finding([P,C,TREE])))
        self.assertFalse(overlapping_developments(finding([P,A]),finding([P,{**C,"span_ids":["foreign"]}])))
    def test_actual_treewalker_and_webmcp_relevance(self):
        self.assertTrue(engineering_relevant(TREE["text"]))
        self.assertIn("ML Systems & Infrastructure",technology_topics(TREE["text"]))
        self.assertTrue(engineering_relevant(WEB))
        self.assertTrue(engineering_relevant("WebMCP tools shipped to Liquid storefronts."))
        self.assertIn("Agentic Commerce & Tool Interoperability",technology_topics(WEB))
        self.assertFalse(engineering_relevant("MCP employee volunteering program"))
        self.assertFalse(engineering_relevant("Generic API gateway migration"))
    def test_targeted_repair_and_foreign_record_rejection(self):
        # Actual BFCM rejected product identities and change wording from artifact.
        b=record("52a64068a58a951350f28b4d","bfcm-war-room","Shopify Search handled an average of 19.2K queries per second across billions of products during the 2026 Black Friday Cyber Monday event\nShopify Functions ran 252K times per second at peak on custom discounts and merchant rules during 2026 BFCM")
        w=record("af843c482d6ef3ee0715568e","webmcp",WEB)
        p=raw(b,"product","Shopify Search","Shopify Search")
        q=raw(b,"product","Shopify Functions","Shopify Functions")
        change=raw(b,"change","Shopify Search handled an average of 19.2K queries per second","Shopify Search")
        wp=raw(w,"product","WebMCP","WebMCP")
        wc=raw(w,"change","Shopify shipped WebMCP tools to every Liquid storefront","WebMCP")
        # Intentionally propose a foreign (already valid) record in repair.
        f,e,calls=execute([b,w],[[group(b,p,q,change),group(w,wp,wc)],[group(w,wp,wc)]])
        repair=next(d for k,d in calls if k=="fact_extraction_repair")
        self.assertEqual([x["evidence_id"] for x in repair["evidence"]],[b["evidence_id"]])
        self.assertEqual(len(repair["repair_groups"]),1)
        self.assertEqual(len(f),1,e)
        self.assertEqual(f[0]["title"],"WebMCP")
        self.assertIn("unknown_outcome_evidence_id",next(x for x in e if x.get("attempt")==2)["issues"])
        self.assertEqual(claim_metrics(e)["repair_evidence_records_sent"],1)
    def test_consolidation_preserves_verified_complementary_claims(self):
        r=record("catalog","option-standardization","Shopify Catalog\n"+A["text"]+"\n"+B["text"]+"\n"+ARCH["text"]+"\n"+C["text"]+"\n"+D["text"])
        p=raw(r,"product","Shopify Catalog","Shopify Catalog")
        x=raw(r,"change",A["text"],A["text"])
        y=raw(r,"change",B["text"],B["text"])
        arch=raw(r,"architecture",ARCH["text"],ARCH["text"])
        # Same change spans anchor the paraphrased groups.
        u={**x,"text":C["text"]};v={**y,"text":D["text"]}
        f,e,_=execute([r],[[group(r,p,x,y,arch),group(r,p,u,v)]])
        self.assertEqual(len(f),1,e)
        self.assertEqual(len(f[0]["consolidated_group_ids"]),2)
        self.assertEqual(len(f[0]["verified_claims"]),6)
        self.assertIn(ARCH["text"],f[0]["architecture"])
        self.assertEqual(claim_metrics(e)["raw_findings"],2)
        self.assertEqual(claim_metrics(e)["unique_developments"],1)
        self.assertEqual(claim_metrics(e)["consolidated_findings"],1)
        self.assertEqual(f[0]["development_id"],development_id(f[0]))
        g,_,_=execute([r],[[group(r,p,x,y,arch),group(r,p,u,v)]],("architecture",))
        self.assertNotIn(ARCH["text"],g[0]["architecture"])
    def test_out_of_scope_not_missing_product(self):
        r=record("mixed","mixed","Machine learning and commerce search context\nInternal API gateway\nMigrated an internal API gateway.")
        p=raw(r,"product","Internal API gateway","Internal API gateway")
        x=raw(r,"change","Migrated an internal API gateway.","Migrated")
        f,e,_=execute([r],[[group(r,p,x)]])
        self.assertFalse(f)
        review=next(x for x in e if x["stage"]=="fact_review")
        self.assertEqual(review["issues"],["engineering_finding_out_of_scope"])
