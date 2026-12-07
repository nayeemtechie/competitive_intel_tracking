import json
import unittest
from datetime import date
from unittest.mock import patch
from intel.structured import analyze_structured, SCHEMA
from intel.llm import complete

class StructuredTests(unittest.TestCase):
    def setUp(self):
        self.d=date(2025,3,21)
        self.records=[{"evidence_id":"actual","source_url":"https://example.com/release","published_at":str(self.d),"text":"NeuralSearch Presets enhancement release","date_quote":str(self.d),"date_origin":"publication_metadata"}]
        self.item={"evidence_id":"actual","title":"NeuralSearch Presets","summary":"New presets","architecture":"Implementation details are not documented in the supplied evidence.","owner_value":"Simpler configuration","maturity":"enhancement"}
    def analyze(self,outputs):
        logs=[]; calls=[]
        def ask(system,prompt,config):
            calls.append((system,config))
            return json.dumps(outputs.pop(0))
        result=analyze_structured({"evidence":self.records},self.records,self.d,self.d,{"provider":"openai"},ask,logs)
        return result,logs,calls
    def test_missing_architecture_repaired(self):
        item={k:v for k,v in self.item.items() if k!="architecture"}
        result,logs,calls=self.analyze([{"findings":[item]},{"findings":[self.item]}])
        self.assertEqual(result,[self.item])
        self.assertIn("missing_architecture",logs[0]["issues"])
        self.assertIn("missing_architecture",calls[1][0])
        self.assertEqual(len(calls),2)
    def test_invalid_type_and_unknown_id_fail_closed(self):
        result,logs,calls=self.analyze([{"findings":[{**self.item,"architecture":{}}]},{"findings":[{**self.item,"evidence_id":"invented"}]}])
        self.assertEqual(result,[])
        self.assertIn("invalid_type_architecture",logs[0]["issues"])
        self.assertIn("unknown_evidence_id",logs[1]["issues"])
    def test_empty_valid_no_retry(self):
        result,logs,calls=self.analyze([{"findings":[]}])
        self.assertEqual(result,[]);self.assertEqual(len(calls),1)
    def test_malformed_envelope(self):
        result,logs,calls=self.analyze([{"wrong":[]},{"findings":[self.item]}])
        self.assertEqual(result,[self.item]);self.assertIn("invalid_response_envelope",logs[0]["issues"])
    @patch("intel.llm.request_json")
    def test_provider_schema(self,request):
        for provider in ("openai","gemini","compatible","anthropic"):
            with self.subTest(provider=provider):
                request.return_value={"content":[{"type":"tool_use","name":"product_findings","input":{"findings":[]}}]} if provider=="anthropic" else {"choices":[{"message":{"content":"{\"findings\":[]}"}}]}
                config={"provider":provider,"key":"fake","model":"test","base_url":"https://example.com","max_output_tokens":100,"timeout_seconds":1,"response_schema":SCHEMA}
                self.assertEqual(json.loads(complete("system","prompt",config)),{"findings":[]})
                payload=request.call_args.args[1]
                if provider=="anthropic": self.assertEqual(payload["tools"][0]["input_schema"],SCHEMA)
                elif provider=="compatible": self.assertNotIn("response_format",payload)
                else: self.assertEqual(payload["response_format"]["json_schema"]["schema"],SCHEMA)
