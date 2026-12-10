import json
import unittest
from intel.facts import review_claims,claim_metrics,check_claim,synthesize
from intel.spans import evidence_spans

# Exact captured record and claims from artifact 16442772483, run 48623405559.
RECORD={"evidence_id":"7333db7fbee78ded77f3ceda","source_url":"https://ir.coveo.com/en/news-events/press-releases/detail/479/coveo-redefines-ecommerce-discovery-with-search-native","published_at":"2026-03-23","date_quote":"March 23, 2026","date_origin":"visible_date_heading","text":"""Coveo Redefines Ecommerce Discovery with Search-Native Conversational AI
March 23, 2026 7:00am EDT
Download as PDF
Coveo Launches Conversational Product Discovery, Unifying Conversations and Commerce Search
MONTREAL, March 23, 2026 /PRNewswire/ - Coveo (TSX: CVO), the leader in AI-powered relevance for digital experiences, today announced the launch of Coveo Conversational Product Discovery, a new capability within Coveo for Commerce that allows shoppers to discover products through natural language conversations embedded directly within the search experience.
Unlike standalone AI chatbots that fragment shopping journeys, Coveo Conversational Product Discovery integrates conversation into the core of commerce search. Shoppers can describe what they need in their own words and receive curated product results grounded in catalog data all while retaining the speed, relevance, and merchandising control that is part of a traditional search experience.
With Coveo Conversational Product Discovery, shoppers can:
Describe shopping needs using natural language
Receive curated product results quickly
Refine results through follow-up questions
Compare products and key attributes
Build bundles of complementary products
By supporting context-aware conversational refinement and product education within search, the experience helps shoppers move from exploratory intent to confident purchase decisions faster.
"Shoppers don't think in keywords," said Peter Curran, general manager of Commerce at Coveo. "Imagine if someone walked into a store and just said 'shoes'. Unfortunately, most digital stores can handle that only if they're lucky."
Built on Coveo's agentic orchestration architecture, the discovery agent coordinates multiple AI capabilities to interpret shopper intent, retrieve relevant products from a retailer's catalog, and assemble responses that remain grounded in catalog data and merchandising rules. Retail teams maintain control through defined layouts, content guardrails, and merchandising directives that shape how results appear.
Key benefits include:
Turning exploratory traffic into revenue by guiding shoppers from vague needs to curated product selections
Preserving high-performing search experiences by augmenting search rather than replacing it with chatbots
Maintaining merchandising control through deterministic layouts and policy-driven AI execution
Dynamically structuring conversational responses through adaptive layouts that combine products, comparisons, and guidance in a cohesive results view
Reducing dead-end experiences with guided refinements and next-best suggestions
Availability
Coveo Conversational Product Discovery is available today as an add-on feature for Coveo for Commerce.
Watch it in action here
About Coveo"""}
ROWS=[
("cf2fa669f5d0231355ebbb3d5","product","Coveo Conversational Product Discovery",[5]),
("c2170a549592ff480f1bac034","change","Launched a new capability allowing shoppers to discover products through natural language conversations embedded directly within the search experience.",[5,6]),
("c76c56716bf954e0e1d195637","capability","Shoppers can describe shopping needs using natural language, receive curated product results quickly, refine results through follow-up questions, compare products and key attributes, and build bundles of complementary products.",[7,8,9,10,11,12]),
("c2e1e9c56f469c3c9571e0670","architecture","Built on Coveo's agentic orchestration architecture, coordinating AI capabilities to interpret intent, retrieve products, and assemble catalog-grounded responses with merchandising control.",[15]),
("ce5ad5e78a0a82ce6ee050ff1","change","Integrates conversation into the core of commerce search instead of using standalone chatbots, preserving speed, relevance, and merchandising control.",[6,18]),
("c84918ea8e8e0f8baa9634524","capability","Supports context-aware conversational refinement and product education within search to help shoppers move from exploratory intent to confident purchases faster.",[13]),
("c321c00ad12cf030e43242021","capability","Maintains merchandising control through defined layouts, content guardrails, and merchandising directives shaping how results appear.",[15,19]),
("c8a9f31707b32114e08a4109b","change","Dynamically structures conversational responses through adaptive layouts combining products, comparisons, and guidance in cohesive results views.",[20]),
("c54d3c774c1678d37f0cdb388","change","Reduces dead-end experiences with guided refinements and next-best suggestions.",[21]),
("c1838d6ddbaf5ed32b665c1f4","potential_value","Potentially improves ecommerce revenue by guiding shoppers from vague needs to curated selections while preserving trusted search experience and merchandising control.",[17,18,19]),
("cb842f7d687838008dcc8f588","availability","Available today as an add-on feature for Coveo for Commerce.",[23])]
CLAIMS=[{"claim_id":cid,"kind":kind,"text":txt,"span_ids":[f"s780c95cfe55e0dd6_{i:02d}" for i in ids]} for cid,kind,txt,ids in ROWS]
SPANS={s["id"]:s for s in evidence_spans(RECORD)}
def yes(k): return {"claim_id":k,"accepted":True,"reason":"supported"}
def no(k): return {"claim_id":k,"accepted":False,"reason":"unsupported"}

class ReviewIntegrityTests(unittest.TestCase):
    def run_review(self,mutate):
        calls=[];events=[]
        def ask(system,prompt,config):
            payload=json.loads(prompt)
            ids=[c["claim_id"] for c in payload["claims"]]
            schema=config["response_schema"]["properties"]["decisions"]["items"]["properties"]["claim_id"]
            self.assertEqual(schema["enum"],ids)
            self.assertEqual(config["usage_kind"],"fact_review" if not calls else "fact_review_repair")
            calls.append(ids)
            return json.dumps(mutate(ids,len(calls)))
        accepted,issues=review_claims(CLAIMS,RECORD,SPANS,{},ask,events)
        return accepted,issues,calls,events
    def test_actual_claims_and_spans(self):
        for claim in CLAIMS:
            self.assertEqual(check_claim({k:v for k,v in claim.items() if k!="claim_id"},RECORD,SPANS),(claim,None))
    def test_all_valid_and_original_mapping(self):
        a,i,c,e=self.run_review(lambda ids,n:{"decisions":[yes(k) for k in ids]})
        self.assertEqual(a,CLAIMS);self.assertEqual(i,[])
        self.assertEqual(c,[[f"C{k:02d}" for k in range(1,12)]])
        self.assertIsNotNone(synthesize(RECORD,a,SPANS))
    def test_unknown_replaces_missing_and_recovery_preserves_rejection(self):
        def mutate(ids,n):
            if n==1: return {"decisions":[no("C03"),yes("foreign-secret")]+[yes(k) for k in ids if k not in ("C03","C07")]}
            return {"decisions":[yes(k) for k in ids]}
        a,i,c,e=self.run_review(mutate)
        self.assertEqual(c[1],["C07"])
        self.assertEqual(a,[x for j,x in enumerate(CLAIMS,1) if j!=3])
        self.assertIn("unknown_claim_id",e[0]["issues"])
        self.assertIn("missing_claim_decision",e[0]["issues"])
        self.assertNotIn("foreign-secret",json.dumps(e))
        self.assertEqual(claim_metrics(e)["review_recovered_decisions"],1)
        self.assertEqual(claim_metrics(e)["semantic_rejected_decisions"],1)
    def test_duplicate_positive_retried_but_negative_binding(self):
        def mutate(ids,n):
            if n==1: return {"decisions":[yes(k) for k in ids]+[yes("C02"),no("C03")]}
            return {"decisions":[yes(k) for k in ids]}
        a,i,c,e=self.run_review(mutate)
        self.assertEqual(c[1],["C02"])
        self.assertNotIn(CLAIMS[2],a)
        self.assertIn("duplicate_claim_id",e[0]["issues"])
    def test_malformed_envelope_bounded(self):
        a,i,c,e=self.run_review(lambda ids,n:{"wrong":"secret"})
        self.assertEqual(a,[]);self.assertEqual(len(c),2)
        self.assertEqual(claim_metrics(e)["review_unresolved_claims"],11)
        self.assertIn("review_integrity_unresolved",i)
        self.assertNotIn("secret",json.dumps(e))
    def test_missing_product_cannot_synthesize(self):
        a,i,c,e=self.run_review(lambda ids,n:{"decisions":[yes(k) for k in ids if k!="C01"]})
        self.assertEqual(c[1],["C01"])
        self.assertIsNone(synthesize(RECORD,a,SPANS))
    def test_no_retry_for_explicit_rejection(self):
        a,i,c,e=self.run_review(lambda ids,n:{"decisions":[no(k) for k in ids]})
        self.assertEqual(a,[]);self.assertEqual(len(c),1)
        self.assertEqual(claim_metrics(e)["semantic_rejected_decisions"],11)
    def test_malformed_known_decision_recovered(self):
        def mutate(ids,n):
            if n==1: return {"decisions":[yes(k) for k in ids]+[{"claim_id":"C04","accepted":"yes","reason":"unsupported"}]}
            return {"decisions":[yes(k) for k in ids]}
        a,i,c,e=self.run_review(mutate)
        self.assertEqual(c[1],["C04"]);self.assertEqual(a,CLAIMS)
