"""Artifact-backed discovery regressions; source outcome fixtures, not HTML."""
import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from intel.discovery import candidate_skip_reason,clean_url,release_index_evidence
from intel.hybrid import run_vendor

ROOT=Path(__file__).resolve().parents[1]
BASE=json.loads((ROOT/"tests/fixtures/discovery_20261213.json").read_text())
CFG=json.loads((ROOT/"config/research.json").read_text())
RULES=CFG["release_index_profiles"]["Adobe Target"]
RECORD,UNRELATED=BASE["release_records"]
START=date.fromisoformat(BASE["week_start"]); END=date.fromisoformat(BASE["week_end"])
URL=RULES[0]["url"]

def page(records):
    return {"url":URL,"text":"Captured accessible source","links":[],"feeds":[],"evidence":records}

class DiscoveryOptimizationTests(unittest.TestCase):
    def test_captured_assets_and_comment_feed(self):
        self.assertEqual(len(BASE["error_cases"]),7)
        for row in BASE["error_cases"]:
            self.assertIn(candidate_skip_reason(clean_url(row["url"])),("unsupported_asset","comment_feed"))
        self.assertEqual(len(BASE["non_skippable_error_cases"]),35)
        for row in BASE["non_skippable_error_cases"]:
            self.assertIsNone(candidate_skip_reason(clean_url(row["url"])),row["url"])
        self.assertIsNone(candidate_skip_reason("https://example.com/blog/pdf-search"))
        self.assertIsNone(candidate_skip_reason("https://example.com/feed/"))

    def test_actual_release_record_only_scoped_heading(self):
        self.assertEqual(release_index_evidence([page([RECORD,UNRELATED])],RULES,START,END),[RECORD["evidence_id"]])
        self.assertEqual(release_index_evidence([page([UNRELATED])],RULES,START,END),[])
        self.assertEqual(release_index_evidence([page([RECORD])],RULES,date(2027,1,1),date(2027,1,7)),[])
        self.assertEqual(release_index_evidence([page([{**RECORD,"text":"Adobe Target release notes\nDecember 11, 2026"}])],RULES,START,END),[])
        self.assertEqual(release_index_evidence([page([{**RECORD,"source_url":"https://example.com/"}])],RULES,START,END),[])

    def run_source(self,records,options=None,fail_primary=False):
        vendor={"name":"Adobe Target","segments":["Content Personalization"],"sources":[{"segment":"Content Personalization","url":URL}]}
        cfg={**CFG,"alternatives":{},**(options or {})}
        calls=[]; trace=[]; seen=[]; received=[]
        def fetch(c,u,h):
            seen.append(u)
            return {**page(records if u==URL else []),"url":u}
        def search(v,s,e,h,config,usage):
            calls.append("fallback" if config.get("fallback_search") else "primary")
            if fail_primary and calls==["primary"]: raise ValueError("provider failed")
            return [{"url":URL.rsplit("/",1)[0]+"/release-notes","label":"Search result"}]
        def facts(c,s,rows,*a):
            received.extend(r["evidence_id"] for r in rows);return [],[]
        with patch("intel.hybrid.research_facts",side_effect=facts):
            _,health,errors=run_vendor(vendor,START,END,None,{},cfg,[],trace,[],fetch=fetch,search=search)
        return calls,trace,seen,received,errors

    def test_release_index_keeps_primary_and_full_records(self):
        calls,trace,seen,received,errors=self.run_source([RECORD,UNRELATED],{"deterministic_first":False})
        self.assertEqual(calls,["primary"])
        self.assertEqual(set(received),{RECORD["evidence_id"],UNRELATED["evidence_id"]})
        self.assertFalse(errors)
        self.assertEqual(seen[0],URL)
        self.assertEqual(seen.count(URL),1)
        self.assertTrue(any(x["stage"]=="fallback_search_skipped" for x in trace))
        self.assertEqual(len(seen),len(set(seen)))

    def test_authoritative_single_source_skips_paid_search_but_keeps_full_records(self):
        calls,trace,seen,received,errors=self.run_source([RECORD,UNRELATED])
        self.assertEqual(calls,[])
        self.assertEqual(set(received),{RECORD["evidence_id"],UNRELATED["evidence_id"]})
        self.assertFalse(errors)
        self.assertTrue(any(x["stage"]=="web_search_skipped" and x["reason"]=="verified_product_release_index" for x in trace))

    def test_unrelated_or_targeted_or_provider_failure_preserves_fallback(self):
        for records,options,failure in [([UNRELATED],{},False),([RECORD],{"benchmark_feature":"specific feature"},False),([RECORD],{"deterministic_first":False},True),([],{},False)]:
            with self.subTest(options=options,failure=failure,records=len(records)):
                calls,trace,seen,received,errors=self.run_source(records,options,failure)
                self.assertEqual(calls,["primary","fallback"])
                self.assertFalse(any(x["stage"]=="fallback_search_skipped" for x in trace))
                if failure: self.assertTrue(errors)

    def test_assets_do_not_consume_candidate_budget_or_hide_explicit_source_errors(self):
        root="https://example.com/"
        asset=root+"blog/release-notes-launch.pdf"
        article=root+"blog/release-notes-new-feature"
        vendor={"name":"Example","segments":["S"],"sources":[{"segment":"S","url":root},{"segment":"S","url":asset}]}
        seen=[];trace=[]
        def fetch(c,u,h):
            seen.append(u)
            if u==asset: raise ValueError("Unsupported content type")
            return {"url":u,"text":"Content","links":[{"url":asset,"label":"Release"},{"url":article,"label":"Launch"}] if u==root else [],"feeds":[],"evidence":[]}
        _,_,errors=run_vendor(vendor,START,END,None,{},{"alternatives":{},"max_search_calls_per_vendor":0,"max_planning_calls_per_vendor":0},[],trace,[],fetch=fetch,search=lambda *a:[])
        self.assertIn(article,seen)
        self.assertEqual(seen.count(asset),1)
        self.assertTrue(any(e.get("reason")=="Unsupported content type" for e in errors))
        self.assertTrue(any(x["stage"]=="candidate_skipped" and x["url"]==asset for x in trace))
