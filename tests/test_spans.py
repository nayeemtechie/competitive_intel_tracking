import unittest
import json
from intel.spans import evidence_spans
from intel.reviewer import validate_review,review_finding
from tests_review_helper import mock_review

# Exact excerpts and rejected claims from run 47783234692, artifact 16044195167.
RECORD={"evidence_id":"7333db7fbee78ded77f3ceda","source_url":"https://ir.coveo.com/en/news-events/press-releases/detail/479/coveo-redefines-ecommerce-discovery-with-search-native","published_at":"2026-03-23","date_quote":"March 23, 2026","date_origin":"visible_date_heading","text":"""Coveo Redefines Ecommerce Discovery with Search-Native Conversational AI
March 23, 2026 7:00am EDT
Download as PDF
Coveo Launches Conversational Product Discovery, Unifying Conversations and Commerce Search
MONTREAL, March 23, 2026 /PRNewswire/ - Coveo (TSX: CVO), the leader in AI-powered relevance for digital experiences, today announced the launch of Coveo Conversational Product Discovery, a new capability within Coveo for Commerce that allows shoppers to discover products through natural language conversations embedded directly within the search experience.
By supporting context-aware conversational refinement and product education within search, the experience helps shoppers move from exploratory intent to confident purchase decisions faster.
Built on Coveo's agentic orchestration architecture, the discovery agent coordinates multiple AI capabilities to interpret shopper intent, retrieve relevant products from a retailer's catalog, and assemble responses that remain grounded in catalog data and merchandising rules. Retail teams maintain control through defined layouts, content guardrails, and merchandising directives that shape how results appear.
Key benefits include:
Turning exploratory traffic into revenue by guiding shoppers from vague needs to curated product selections
Preserving high-performing search experiences by augmenting search rather than replacing it with chatbots
Maintaining merchandising control through deterministic layouts and policy-driven AI execution
Dynamically structuring conversational responses through adaptive layouts that combine products, comparisons, and guidance in a cohesive results view
Reducing dead-end experiences with guided refinements and next-best suggestions
Availability
Coveo Conversational Product Discovery is available today as an add-on feature for Coveo for Commerce."""}
FINDING={"title":"Coveo Launches Conversational Product Discovery to Integrate Conversational AI in Ecommerce Search","summary":"Coveo released a new feature named Conversational Product Discovery within Coveo for Commerce that enables shoppers to discover products through natural language conversations embedded directly in the search interface, blending conversational AI with traditional commerce search experiences.","architecture":"The system supports context-aware conversational refinement and adaptive layouts combining product listings, comparisons, and guidance.","owner_value":"This capability enhances shopper experience by enabling natural language product discovery, supporting exploratory intents by guiding shoppers from vague needs to curated selections quickly, preserving effective search experiences over standalone chatbots, and maintaining retailer merchandising control, ultimately increasing conversion potential and reducing dead-end interactions.","maturity":"ga","published_at":"2026-03-23","evidence_id":RECORD["evidence_id"],"source_url":RECORD["source_url"]}
class SpanTests(unittest.TestCase):
    def setUp(self):
        self.spans=evidence_spans(RECORD)
        def ids(*prefixes):
            return [next(s["id"] for s in self.spans if s["text"].startswith(p)) for p in prefixes]
        refs={"title":ids("Coveo Launches"),"summary":ids("MONTREAL"),"architecture":ids("By supporting","Dynamically structuring"),"owner_value":ids("MONTREAL","Turning exploratory","Preserving high","Maintaining merchandising","Reducing dead"),"maturity":ids("Coveo Conversational Product Discovery is available")}
        self.verdict={"accept":True,"claims":[{"field":k,"claim":FINDING[k],"status":"supported","reason":"source_support","evidence_span_ids":v} for k,v in refs.items()]}
    def test_actual_noncontiguous_rejections(self):
        old_arch="By supporting context-aware conversational refinement and product education within search, the experience helps shoppers move from exploratory intent to confident purchase decisions faster.\n...\nDynamically structuring conversational responses through adaptive layouts that combine products, comparisons, and guidance in a cohesive results view"
        old_owner="Key benefits include:\nTurning exploratory traffic into revenue by guiding shoppers from vague needs to curated product selections\nPreserving high-performing search experiences by augmenting search rather than replacing it with chatbots\nMaintaining merchandising control through deterministic layouts and policy-driven AI execution\nReducing dead-end experiences with guided refinements and next-best suggestions"
        self.assertNotIn(old_arch,RECORD["text"]);self.assertNotIn(old_owner,RECORD["text"])
        ok,issues,details=validate_review(self.verdict,FINDING,RECORD)
        self.assertTrue(ok,issues)
        self.assertEqual(len(details[2]["evidence_spans"]),2)
        self.assertEqual(len(details[3]["evidence_spans"]),5)
    def test_deterministic_offsets_and_cross_record(self):
        self.assertEqual(self.spans,evidence_spans(RECORD))
        for s in self.spans: self.assertEqual(RECORD["text"][s["start"]:s["end"]],s["text"])
        foreign=evidence_spans({**RECORD,"source_url":"https://example.com/other"})[0]["id"]
        self.verdict["claims"][2]["evidence_span_ids"].append(foreign)
        self.assertIn("unknown_evidence_span:architecture",validate_review(self.verdict,FINDING,RECORD)[1])
    def test_partial_claim_rejected(self):
        self.verdict["claims"][2]["claim"]="The system supports context-aware conversational refinement"
        self.assertIn("incomplete_claim_coverage:architecture",validate_review(self.verdict,FINDING,RECORD)[1])
    def test_missing_and_duplicate_spans(self):
        self.verdict["claims"][2]["evidence_span_ids"]=[]
        self.assertIn("missing_evidence_span:architecture",validate_review(self.verdict,FINDING,RECORD)[1])
        self.verdict["claims"][2]["evidence_span_ids"]=[self.spans[0]["id"]]*2
        self.assertIn("invalid_span_count_or_duplicate:architecture",validate_review(self.verdict,FINDING,RECORD)[1])
    def test_maturity_requires_cited_availability(self):
        self.verdict["claims"][-1]["evidence_span_ids"]=[self.spans[0]["id"]]
        self.assertIn("maturity_span_unsupported",validate_review(self.verdict,FINDING,RECORD)[1])
    def test_date_and_source_mismatch(self):
        self.assertIn("invalid_publication_provenance",validate_review(self.verdict,{**FINDING,"published_at":"2026-03-24"},RECORD)[1])
        self.assertIn("review_source_mismatch",validate_review(self.verdict,{**FINDING,"source_url":"https://example.com"},RECORD)[1])
    def test_private_resolved_diagnostics(self):
        def ask(system,prompt,config):
            data=json.loads(prompt)
            self.assertNotIn("source_text",data)
            self.assertEqual(config["usage_kind"],"evidence_review")
            return json.dumps(self.verdict)
        ok,diag=review_finding("Coveo",FINDING,RECORD,{},ask)
        self.assertTrue(ok)
        self.assertTrue(diag["claims"][2]["evidence_spans"][0]["text"].startswith("By supporting"))
