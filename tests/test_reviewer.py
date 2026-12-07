import unittest
from intel.reviewer import validate_review,review_finding
from intel.evidence import extract_records
from tests_review_helper import mock_review
import json

# Reduced excerpt from actual run 47689790313; identical evidence ID in 47750470361.
RECORD={"evidence_id":"e0f00155a4e92cfb6c79a4ad","published_at":"2025-03-21","date_quote":"March 21, 2025","date_origin":"visible_date_heading","text":"March 21, 2025\nThese presets, available to NeuralSearch customers today, let you configure NeuralSearch with a single click. Default\nBlend semantic and keyword search on every query, giving priority to exact keyword matches but with semantic matches mixed in.\nConservative\nOnly run semantic search on queries that wouldn’t get any results for keyword searches."}
FINDING={"title":"NeuralSearch Presets","summary":"Ready-to-use configurations","architecture":"Blend semantic and keyword search on every query","owner_value":"Potential simpler configuration","maturity":"ga","published_at":"2025-03-21"}
class ReviewerTests(unittest.TestCase):
    def verdict(self):
        return json.loads(mock_review({"finding":FINDING,"source_text":RECORD["text"],"publication_date_evidence":RECORD["date_quote"]}))
    def test_valid_contract(self):
        self.assertTrue(validate_review(self.verdict(),FINDING,RECORD)[0])
    def test_fabricated_quote(self):
        v=self.verdict();v["claims"][2]["evidence_span_ids"]=["invented"]
        self.assertIn("unknown_evidence_span:architecture",validate_review(v,FINDING,RECORD)[1])
    def test_missing_field_and_legacy_accept(self):
        v=self.verdict();v["claims"].pop()
        self.assertIn("missing_review_field:maturity",validate_review(v,FINDING,RECORD)[1])
        self.assertFalse(validate_review({"accept":True},FINDING,RECORD)[0])
    def test_rejection_private_and_usage(self):
        v=self.verdict();v["accept"]=False;v["claims"][2].update(status="unsupported",reason="unsupported_claim")
        def ask(system,prompt,config):
            self.assertEqual(config["usage_kind"],"evidence_review")
            return json.dumps(v)
        ok,diag=review_finding("Algolia",FINDING,RECORD,{},ask)
        self.assertFalse(ok);self.assertIn("unsupported:architecture:unsupported_claim",diag["issues"])
        self.assertEqual(diag["rejected_analysis"]["architecture"],FINDING["architecture"])
    def test_press_release_date_variants(self):
        # Synthetic Coveo-style markup; failed run retained no raw HTML.
        for header in ("March 23, 2026 8:00 AM EDT","MONTREAL — March 23, 2026 — Coveo announces conversational product discovery.","MONTREAL, March 23, 2026 /PRNewswire/"):
            with self.subTest(header=header):
                html="<article><h1>Conversational Product Discovery</h1><p>"+header+"</p><p>Coveo announces conversational product discovery within commerce search.</p></article>"
                self.assertEqual(extract_records("https://ir.coveo.com/release",html)[0]["published_at"],"2026-03-23")
    def test_modified_not_publication(self):
        self.assertFalse(extract_records("https://example.com",'<meta property="article:modified_time" content="2026-03-23"><p>Generic product description with no publication date evidence.</p>'))
