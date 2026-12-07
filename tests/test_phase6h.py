import unittest
from datetime import date
from intel.evidence import extract_records, headline_only, publication_valid, maturity_supported
from intel.reviewer import claim_norm
# Exact header and selected body lines from artifact 16042627088, run 47781719301.
HEADER="March 23, 2026 7:00am EDT\nDownload as PDF\nCoveo Launches Conversational Product Discovery, Unifying Conversations and Commerce Search"
BODY="MONTREAL, March 23, 2026 /PRNewswire/ - Coveo (TSX: CVO), the leader in AI-powered relevance for digital experiences, today announced the launch of Coveo Conversational Product Discovery, a new capability within Coveo for Commerce that allows shoppers to discover products through natural language conversations embedded directly within the search experience.\nBuilt on Coveo's agentic orchestration architecture, the discovery agent coordinates multiple AI capabilities to interpret shopper intent, retrieve relevant products from a retailer's catalog, and assemble responses that remain grounded in catalog data and merchandising rules."
class ConsolidationTests(unittest.TestCase):
    def test_actual_coveo_fragments(self):
        html="<article>"+ "".join("<p>"+s+"</p>" for s in (HEADER+"\n"+BODY).splitlines())+"</article>"
        records=extract_records("https://ir.coveo.com/release",html)
        self.assertEqual(len(records),1)
        self.assertIn("agentic orchestration",records[0]["text"])
        self.assertTrue(publication_valid(records[0]))
        self.assertFalse(headline_only(records[0]))
        self.assertTrue(headline_only({"text":HEADER}))
        self.assertFalse(maturity_supported("ga",records[0]["text"]))
        self.assertTrue(maturity_supported("announced",records[0]["text"]))
    def test_same_day_changelog_not_merged(self):
        html="<h2>March 23, 2026</h2><p>Feature one improves query ranking and catalog relevance.</p><p>More details on feature one.</p><p>Further documentation.</p><h2>March 23, 2026</h2><p>Feature two improves recommendation placement controls.</p>"
        self.assertEqual(len(extract_records("https://example.com/changelog",html)),2)
    def test_date_and_typography(self):
        r={"published_at":"2026-03-23","date_quote":"March 23, 2026","date_origin":"publication_metadata","text":BODY}
        self.assertTrue(publication_valid(r))
        self.assertFalse(publication_valid({**r,"published_at":"2026-03-24"}))
        self.assertEqual(claim_norm("retailer’s  catalog"),claim_norm("retailer's catalog"))
        self.assertNotEqual(claim_norm("not available"),claim_norm("available"))
