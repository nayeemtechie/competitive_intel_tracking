import unittest
from datetime import date
from unittest.mock import patch
from intel.evidence import extract_records, parse_date, validate_reference
from intel.hybrid import search_payload, search_preflight
from intel.llm import safe_api_error

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.start=date(2025,4,14); self.end=date(2025,4,20)
        # Synthetic reduced HTML fixture representing the documented GPT-4.1 launch date.
        self.url="https://openai.com/index/gpt-4-1/"
        self.html='<meta property="article:published_time" content="2025-04-14T10:00:00Z"><article><h1>Introducing GPT-4.1 in the API</h1><p>GPT-4.1, GPT-4.1 mini and GPT-4.1 nano are available in the API.</p></article>'
        self.item={"title":"GPT-4.1 launch","summary":"New models in API","architecture":"Model family","owner_value":"Model choice","maturity":"ga"}
    def test_known_release_fixture(self):
        records=extract_records(self.url,self.html,self.start,self.end)
        self.assertEqual(len(records),1)
        self.assertEqual(records[0]["published_at"],"2025-04-14")
        self.assertEqual(records,extract_records(self.url,self.html,self.start,self.end))
        result,reason=validate_reference({**self.item,"evidence_id":records[0]["evidence_id"]},records,self.start,self.end)
        self.assertIsNone(reason); self.assertEqual(result["source_url"],self.url)
    def test_heading_scope(self):
        html='<h2>April 14, 2025</h2><p>New ranking controls available for merchandising teams.</p><h2>April 21, 2025</h2><p>Another release outside the requested research interval.</p>'
        records=extract_records(self.url,html,self.start,self.end)
        self.assertEqual(len(records),1)
        self.assertNotIn("Another release",records[0]["text"])
    def test_no_modified_date(self):
        self.assertEqual(extract_records(self.url,'<meta property="article:modified_time" content="2025-04-14"><p>Unrelated generic product marketing content without publication date.</p>'),[])
    def test_jsonld(self):
        html='<script type="application/ld+json">{"@type":"BlogPosting","datePublished":"2025-04-14"}</script><p>Product release with supporting content from the vendor.</p>'
        self.assertEqual(extract_records(self.url,html)[0]["date_origin"],"json_ld_publication")
    def test_dates(self):
        for value in ("14 April 2025","Apr 14, 2025","April 14th, 2025","April\u00a014, 2025","2025-04-14"):
            self.assertEqual(parse_date(value),self.start)
    def test_rejections(self):
        records=extract_records(self.url,self.html)
        eid=records[0]["evidence_id"]
        for change,reason in [({"evidence_id":"invented"},"unknown_evidence_id"),({"maturity":"invented"},"invalid_maturity"),({"published_at":"2025-04-15"},"date_conflicts_with_evidence"),({"summary":""},"missing_summary")]:
            self.assertEqual(validate_reference({**self.item,"evidence_id":eid,**change},records,self.start,self.end)[1],reason)
        self.assertEqual(validate_reference({**self.item,"evidence_id":eid},records,date(2025,4,15),self.end)[1],"date_outside_window")
    def test_search_payload(self):
        self.assertEqual(search_payload("gpt-4.1-mini","test")["tools"],[{"type":"web_search"}])
        self.assertNotIn("include",search_payload("gpt-4.1-mini","test"))
    @patch.dict("os.environ",{"OPENAI_API_KEY":"fake","SEARCH_PROVIDER":"openai"})
    @patch("intel.hybrid.request_json")
    def test_preflight(self,request):
        request.return_value={"output":[{"type":"web_search_call","status":"completed"}]}
        self.assertEqual(search_preflight({"search_provider":"openai","search_model":"gpt-4.1-mini"},[])["status"],"ok")
        request.return_value={"output":[]}
        self.assertEqual(search_preflight({"search_provider":"openai","search_model":"gpt-4.1-mini"},[])["status"],"failed")
    def test_safe_errors(self):
        detail=safe_api_error(b'{"error":{"code":"unsupported_parameter","param":"max_tool_calls","message":"secret-value"}}')
        self.assertEqual(detail["api_error_param"],"max_tool_calls")
        self.assertNotIn("secret-value",str(detail))
