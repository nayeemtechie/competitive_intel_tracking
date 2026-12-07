import json
import unittest
from datetime import date
from intel.evidence import maturity_options,maturity_supported,publication_valid
from intel.reviewer import coverage_complete
from intel.structured import analyze_structured
# Reduced verbatim excerpts of the five actual records in artifact 16063866279.
CASES=[
("Algolia","2025-03-21","These presets, available to NeuralSearch customers today, let you configure NeuralSearch with a single click.","ga"),
("Coveo","2026-03-23","Coveo Conversational Product Discovery is available today as an add-on feature for Coveo for Commerce.","ga"),
("Bloomreach","2025-01-08","We are excited to share two new enhancements in multi-language semantic search.\nAdditional language support: Bulgarian and Croatian catalogs can now benefit from semantic search capabilities.","enhancement"),
("Constructor","2025-11-06","That’s why we’re excited to unveil the newest addition to our Agentic Suite, which gives retailers the intelligence infrastructure to match — and exceed — the expectations set for product discovery by LLM-native interfaces.","announced"),
("Adobe Target","2026-04-07","iOS Target 5.1.0\nAdded timeout parameter to the prefetchContent API.","enhancement")]
class Phase6JTests(unittest.TestCase):
    def test_live_vendor_maturity_signals(self):
        for name,d,text,expected in CASES:
            with self.subTest(name=name):
                self.assertIn(expected,maturity_options(text))
                self.assertIn("unknown",maturity_options(text))
                if expected!="ga": self.assertNotIn("ga",maturity_options(text))
    def test_bloomreach_actual_connector(self):
        text="Bloomreach enhanced its semantic search capabilities by improving product type keyword precision for all non-English languages and extending semantic search support to Bulgarian and Croatian catalogs, improving search recall and product discovery for non-English markets."
        gap=text.index(" and extending")+1
        covered=set(range(len(text)))-set(range(gap,gap+3))
        self.assertTrue(coverage_complete(text,covered))
    def test_negations_qualifiers_and_numbers_preserved(self):
        for word in ("not","only","or","unless","may","all","without","never","10","%","API","anderson"):
            text="supports "+word+" catalog retrieval"
            covered=set(range(len(text)))-set(range(9,9+len(word)))
            self.assertFalse(coverage_complete(text,covered),word)
        self.assertFalse(coverage_complete("and supports search",set(range(4,19))))
    def test_maturity_repair_and_diagnostics(self):
        _,d,text,_=CASES[-1]
        record={"evidence_id":"sdk","source_url":"https://developer.adobe.com/client-sdks/solution/adobe-target/release-notes","published_at":d,"date_origin":"visible_date_heading","date_quote":"April 7, 2026","text":"April 7, 2026\n"+text}
        item={"evidence_id":"sdk","title":"iOS Target 5.1.0","summary":"Added timeout parameter","architecture":"prefetchContent API","owner_value":"Potential timeout control","maturity":"ga"}
        calls=[];logs=[]
        def ask(system,prompt,config):
            calls.append(system)
            self.assertEqual(json.loads(prompt)["evidence"][0]["supported_maturity_options"],["enhancement","unknown"])
            return json.dumps({"findings":[{**item,"maturity":"ga" if len(calls)==1 else "enhancement"}]})
        out=analyze_structured({},[record],date.fromisoformat(d),date.fromisoformat(d),{"provider":"openai"},ask,logs)
        self.assertEqual(len(calls),2)
        self.assertEqual(out[0]["maturity"],"enhancement")
        self.assertIn("unsupported_maturity",logs[0]["issues"])
        self.assertEqual(logs[0]["rejected_analysis"][0]["analysis"]["maturity"],"ga")
        self.assertIn("For each rejected maturity classification",calls[1])
        self.assertTrue(publication_valid(record))
    def test_no_availability_from_version(self):
        self.assertFalse(maturity_supported("ga","SDK 5.1.0"))
        self.assertFalse(maturity_supported("enhancement","SDK 5.1.0"))
        self.assertFalse(maturity_supported("invalid","SDK 5.1.0"))
