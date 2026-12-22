import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
from intel.budget import Budget, BudgetExhausted, load_policy, tokens
from intel.llm import request_json, complete
from intel.hybrid import qualify_by_vendor, run_vendor
from datetime import date

ROOT=Path(__file__).resolve().parents[1]
PAYLOAD={"model":"gpt-4.1-mini","max_output_tokens":100,"input":"test"}

def budget(**overrides):
    return Budget({**load_policy(),**overrides})

class CostGovernanceTests(unittest.TestCase):
    def test_offline_transport_blocks_even_with_credentials(self):
        with patch.dict(os.environ,{"INTEL_OFFLINE":"1"}),patch("intel.llm.urlopen") as send:
            with self.assertRaises(RuntimeError):
                request_json("https://example.com",PAYLOAD,{},1)
            send.assert_not_called()

    def test_attempt_usage_and_retry_budget(self):
        b=budget(max_api_calls_per_vendor=1);log=[]
        with patch.dict(os.environ,{"INTEL_OFFLINE":"0"}),patch("intel.llm.urlopen",side_effect=URLError("simulated")) as send,patch("intel.llm.time.sleep"):
            with self.assertRaises(BudgetExhausted):
                request_json("https://example.com",PAYLOAD,{},1,log,budget=b,vendor="Algolia")
            self.assertEqual(send.call_count,1)
        r=b.report()
        self.assertEqual(r["calls_by_vendor"],{"Algolia":1})
        self.assertEqual(r["blocked_calls"][0]["budget_reason"],"vendor_call_limit")
        self.assertTrue(log[0]["usage_estimated"])
        self.assertGreater(r["estimated_cost_usd"],0)

    def test_token_and_cost_limits_prevent_transport(self):
        for limits,reason in [({"max_total_tokens":0},"token_budget"),({"max_estimated_cost_usd":0},"estimated_cost_limit"),({"rates_usd":{}},"missing_model_rate")]:
            b=budget(**limits)
            with patch.dict(os.environ,{"INTEL_OFFLINE":"0"}), patch("intel.llm.urlopen") as send:
                with self.assertRaises(BudgetExhausted) as err:
                    request_json("https://example.com",PAYLOAD,{},1,budget=b,vendor="A")
                self.assertEqual(err.exception.safe_detail["budget_reason"],reason)
                send.assert_not_called()

    def test_provider_accounting_normalizes_usage_and_vendor_limits(self):
        b=budget(max_api_calls_per_vendor=1,vendor_overrides={"B":2})
        log=[]
        for provider,model,usage,response in [
            ("openai","gpt-4.1-mini",{"prompt_tokens":12,"completion_tokens":6},{"choices":[{"message":{"content":"ok"}}]}),
            ("anthropic","mock",{"input_tokens":10,"output_tokens":7,"cache_read_input_tokens":3},{"content":[{"type":"text","text":"ok"}]}),
            ("gemini","mock",{"prompt_tokens":11,"completion_tokens":4},{"choices":[{"message":{"content":"ok"}}]}),
            ("compatible","mock",{"prompt_tokens":8,"completion_tokens":2},{"choices":[{"message":{"content":"ok"}}]})]:
            b.policy["rates_usd"][provider+"/"+model]={"input_per_million":1,"output_per_million":2,"web_tool_call":0}
            cfg={"provider":provider,"model":model,"base_url":"https://example.com","key":"mock","max_output_tokens":100,"timeout_seconds":1,"budget":b,"usage_log":log,"vendor":provider}
            with patch.dict(os.environ,{"INTEL_OFFLINE":"0"}),patch("intel.llm.urlopen",return_value=io.BytesIO(json.dumps({"usage":usage,**response}).encode())):
                self.assertEqual(complete("system","prompt",cfg),"ok")
        self.assertEqual(b.total_tokens,63)
        self.assertEqual(len(b.report()["providers"]),4)
        self.assertEqual(len(log),4)
        self.assertEqual(tokens({"input_tokens":2,"output_tokens":3,"cache_creation_input_tokens":4}),(6,3))

    def test_budget_exhaustion_cannot_promote_captured_qualification(self):
        capture=json.loads((ROOT/"tests/fixtures/qualification_calibration.json").read_text())["findings"]
        b=budget(max_total_tokens=0)
        config={"provider":"openai","model":"gpt-4.1-mini","base_url":"https://example.com","key":"mock","max_output_tokens":100,"timeout_seconds":1,"budget":b}
        with patch.dict(os.environ,{"INTEL_OFFLINE":"0"}),patch("intel.llm.urlopen") as send:
            accepted,held,_=qualify_by_vendor(capture,config)
            send.assert_not_called()
        self.assertFalse(accepted)
        self.assertEqual(len(held),len(capture))
        self.assertTrue(b.events)

    def test_discovery_only_never_invokes_models(self):
        capture=json.loads((ROOT/"tests/fixtures/discovery_20261213.json").read_text())
        r=capture["release_records"][0];url=r["source_url"]
        v={"name":"Adobe Target","segments":["Content Personalization"],"sources":[{"url":url,"segment":"Content Personalization"}]}
        def fetch(*args): return {"url":url,"text":"captured","links":[],"feeds":[],"evidence":[r]}
        with patch("intel.hybrid.research_facts") as extract,patch("intel.hybrid.discover") as search:
            findings,health,errors=run_vendor(v,date.fromisoformat(capture["week_start"]),date.fromisoformat(capture["week_end"]),None,{},{"alternatives":{},"stage":"discovery"},[],[],[],fetch=fetch,search=search)
            search.assert_not_called();extract.assert_not_called()
        self.assertFalse(findings);self.assertTrue(health);self.assertFalse(errors)

    def test_registry_and_schedule_and_pr_workflow(self):
        self.assertEqual(len(json.loads((ROOT/"site/vendors.json").read_text())),29)
        self.assertIn("30 2 * * 1",(ROOT/".github/workflows/weekly.yml").read_text())
        for p in (ROOT/".github/workflows").glob("*replay.yml"):
            self.assertNotIn("pull_request:",p.read_text())
        ci=(ROOT/".github/workflows/offline-regression.yml").read_text()
        self.assertIn("pull_request:",ci);self.assertNotIn("secrets.",ci)
        self.assertIn("intel.offline_tests",ci)
