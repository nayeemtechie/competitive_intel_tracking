import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
from intel.scheduler_intake import load_intake, compare
from intel.hybrid import run_vendor

START=date(2026,12,21); END=date(2026,12,27)
NOW=datetime(2026,12,28,8,tzinfo=ZoneInfo("Asia/Kolkata"))
ROOT="https://docs.example.com/releases"
CAND=ROOT+"/new-feature"
VENDOR={"name":"Example","segments":["Search & Discovery"],"sources":[{"url":ROOT,"segment":"Search & Discovery"}]}
KEY=("Example","Search & Discovery")
CFG={"alternatives":{},"max_search_calls_per_vendor":2,"max_planning_calls_per_vendor":0}
ROW={"company":KEY[0],"segment":KEY[1],"status":"complete","urls":[CAND]}
def handoff(**changes):
    return {"schema_version":1,"week_start":str(START),"week_end":str(END),"generated_at":"2026-12-28T06:20:00+05:30","segments":[ROW],**changes}

class IntakeTests(unittest.TestCase):
    def load(self,data):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"input.json";p.write_text(json.dumps(data))
            return load_intake(p,[VENDOR],CFG,START,END,NOW)
    def test_valid_window(self):
        report,data=self.load(handoff())
        self.assertEqual(report["status"],"available")
        self.assertEqual(data[KEY]["urls"],[CAND])
    def test_missing_stale_future_wrong_window_or_schema(self):
        self.assertEqual(load_intake(None,[VENDOR],CFG,START,END,NOW)[0]["reason"],"no_handoff")
        for changes in ({"week_end":"2026-12-20"},{"generated_at":"2026-12-28T09:00:00+05:30"},
                        {"generated_at":"2026-12-27T23:59:00+05:30"},{"generated_at":"2026-12-28T06:00:00"},
                        {"schema_version":2},{"extra":"invalid"}):
            with self.subTest(changes=changes):
                r,rows=self.load(handoff(**changes));self.assertEqual(r["status"],"unavailable");self.assertFalse(rows)
    def test_segment_fallback_no_candidates_partial_duplicates_and_unsafe_urls(self):
        for rows in ([],[dict(ROW,status="partial")],[dict(ROW,urls=[])],[ROW,ROW],
                     [dict(ROW,urls=["https://evil.example/new"])],[dict(ROW,urls=["http://docs.example.com/new"])],
                     [dict(ROW,urls=["https://user@docs.example.com/new"])],[dict(ROW,urls=[CAND,CAND])]):
            with self.subTest(rows=rows):
                r,data=self.load(handoff(segments=rows))
                self.assertEqual(r["status"],"unavailable");self.assertEqual(data[KEY]["urls"],[])
    def test_segment_specific_domains(self):
        other={**VENDOR,"segments":[KEY[1],"Other"],"sources":VENDOR["sources"]+[{"segment":"Other","url":"https://other.example.com/"}]}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"handoff.json";p.write_text(json.dumps(handoff(segments=[dict(ROW,urls=["https://other.example.com/launch"])])))
            r,rows=load_intake(p,[other],CFG,START,END,NOW)
            self.assertEqual(r["status"],"unavailable")
    def run_case(self,mode,intake,valid=True):
        calls=[];seen=[];trace=[];records=[]
        def fetch(c,u,h):
            seen.append(u)
            evidence=[{"evidence_id":"source-record","source_url":u,"published_at":str(END),"date_origin":"visible_date_heading","text":"Confirmed dated product release"}] if u==CAND and valid else []
            return {"url":u,"text":"Retrieved official content","links":[],"feeds":[],"evidence":evidence}
        def search(*a):
            calls.append(a[0]);return [{"url":CAND,"label":"New feature release"}]
        def extract(company,seg,rows,*args):
            records.extend(rows);return [],[]
        with patch("intel.hybrid.research_facts",side_effect=extract):
            run_vendor(VENDOR,START,END,None,{},dict(CFG,scheduler_mode=mode,scheduler_intake=intake),[],trace,[],fetch=fetch,search=search)
        return calls,seen,trace,records
    def test_shadow_never_replaces_existing_discovery(self):
        _,rows=self.load(handoff())
        calls,seen,trace,records=self.run_case("shadow",rows)
        self.assertTrue(calls);self.assertTrue(records)
        self.assertEqual(compare(rows,trace,[])["observed_source_overlap"],1)
    def test_preferred_valid_scheduler_avoids_web_search_but_refetches_and_extracts(self):
        _,rows=self.load(handoff())
        calls,seen,trace,records=self.run_case("preferred",rows)
        self.assertFalse(calls);self.assertIn(ROOT,seen);self.assertIn(CAND,seen)
        self.assertEqual(len(records),1)
        self.assertTrue(any(e.get("decision")=="scheduler" for e in trace))
    def test_preferred_falls_back_when_scheduler_missing_or_unverified(self):
        _,rows=self.load(handoff())
        for data,valid in (({},True),(rows,False)):
            calls,seen,trace,records=self.run_case("preferred",data,valid)
            self.assertTrue(calls)
            self.assertTrue(any(e.get("decision")=="fallback" for e in trace))

    def test_corrupt_and_oversized_handoffs_fall_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"input.json"
            for raw in (b"{invalid",b"["*200000):
                p.write_bytes(raw)
                r,data=load_intake(p,[VENDOR],CFG,START,END,NOW)
                self.assertEqual(r["status"],"unavailable");self.assertFalse(data)
    def test_engineering_scheduler_only_at_search_boundary_and_failed_candidate_fallback(self):
        from intel.articles import article_records
        from test_articles import URL,html
        from intel.engineering import ENGINEERING_SEGMENTS
        seg=ENGINEERING_SEGMENTS[1]
        root="https://shopify.engineering/"
        vendor={"name":"Shopify Engineering","source_type":"engineering","segments":[seg],"sources":[{"segment":seg,"url":root}]}
        record,_=article_records(URL,html(str(END)))
        for valid in (True,False):
            calls=[];seen=[];trace=[];extracted=[]
            def fetch(c,u,h):
                seen.append(u)
                return {"url":u,"text":"Retrieved source","links":[],"feeds":[],"evidence":record if u==URL and valid else []}
            def search(*args):
                calls.append(1);return []
            def extract(c,s,rows,*a):
                extracted.extend(rows);return [],[]
            cfg=dict(CFG,scheduler_mode="preferred",scheduler_intake={(vendor["name"],seg):{"reason":"validated_candidates","urls":[URL]}})
            with patch("intel.hybrid.research_facts",side_effect=extract):
                run_vendor(vendor,START,END,None,{},cfg,[],trace,[],fetch=fetch,search=search)
            self.assertIn(root,seen);self.assertIn(URL,seen)
            self.assertEqual(bool(calls),not valid)
            self.assertEqual(bool(extracted),valid)
