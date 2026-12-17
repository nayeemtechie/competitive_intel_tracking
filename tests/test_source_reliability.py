"""Regression evidence from the actual weekly run; parser DOMs are synthetic."""
import json
import unittest
from pathlib import Path
from datetime import date
from unittest.mock import patch
from intel.facts import review_claims,check_claim,research_facts
from intel.spans import evidence_spans
from intel.articles import article_records
from intel.engineering import engineering_relevant,technology_topics
from intel.hybrid import run_vendor
from intel.discovery import index_children
from test_articles import BODY,URL

ROOT=Path(__file__).resolve().parents[1]
DATA=json.loads((ROOT/"tests/fixtures/source_reliability_20261213.json").read_text())
START=date(2026,12,7);END=date(2026,12,13)

def checked(record,rows):
    spans={s["id"]:s for s in evidence_spans(record)}
    claims=[]
    for row in rows:
        c,why=check_claim({k:row[k] for k in ("kind","text","span_ids")},record,spans)
        if not c or c["claim_id"]!=row["claim_id"]: raise AssertionError(why or "Claim fingerprint mismatch")
        claims.append(c)
    return claims,spans

class SourceReliability(unittest.TestCase):
    def test_flutter_review_context_and_binding_rejection(self):
        r=DATA["flutter_record"]; rev=DATA["flutter_review"]
        claims,spans=checked(r,rev["accepted_claim_details"]+rev["rejected_claims"])
        calls=[]
        reject={x["claim_id"] for x in rev["rejected_claims"]}
        def ask(system,prompt,cfg):
            p=json.loads(prompt);calls.append(p)
            self.assertIn("identity_context",p)
            self.assertEqual(p["identity_context"]["source_url"],r["source_url"])
            self.assertTrue(any("minimum Flutter" in x["text"] for x in p["identity_context"]["change_context"]))
            return json.dumps({"decisions":[{"claim_id":c["claim_id"],"accepted":claims[int(c["claim_id"][1:])-1]["claim_id"] not in reject,
               "reason":"supported" if claims[int(c["claim_id"][1:])-1]["claim_id"] not in reject else "insufficient_context"} for c in p["claims"]]})
        accepted,issues=review_claims(claims,r,spans,{},ask)
        self.assertEqual(len(calls),1)
        self.assertEqual({c["claim_id"] for c in accepted},{x["claim_id"] for x in rev["accepted_claim_details"]})
        self.assertEqual(issues.count("claim_not_accepted"),2)

    def test_airbnb_reviewed_claims_route_to_qualification_not_auto_accept(self):
        r=DATA["airbnb_record"];claims,spans=checked(r,DATA["airbnb_review"]["accepted_claim_details"])
        self.assertTrue(engineering_relevant(" ".join(c["text"] for c in claims if c["kind"]!="potential_value")))
        self.assertIn("Generative & Agentic AI",technology_topics("multilingual language models"))
        self.assertFalse(engineering_relevant("Generic infrastructure project for payroll and finance."))

    def test_actual_diagnostics_remain_fail_closed(self):
        from collections import Counter
        counts=Counter((x["company"],issue) for x in DATA["engineering_failures"] for issue in x["article_diagnostics"]["issues"])
        self.assertEqual(counts["Walmart Global Tech","canonical_identity_conflict"],11)
        self.assertEqual(counts["Target Tech","article_publication_date_missing"],9)
        self.assertEqual(counts["Uber Engineering","article_identity_unverified"],12)
        self.assertFalse(article_records(URL,'<main><p>Generic infrastructure</p></main>')[0])
        r,d=article_records(URL,'<html><head><link rel="canonical" href="https://shopify.engineering/other?token=private"></head><main>'+BODY+'</main></html>')
        self.assertFalse(r);self.assertEqual(d["canonical_conflicts"][0]["origin"],"canonical")
        self.assertNotIn("private",json.dumps(d))

    def test_marked_header_publication_date_and_no_guessing(self):
        def html(header,tail=""):
            return '<html><head><link rel="canonical" href="'+URL+'"><meta property="og:type" content="article"></head><body><main><h1>Commerce search ranking</h1>'+header+'<article>'+BODY+'</article>'+tail+'</main></body></html>'
        r,d=article_records(URL,html('<span itemprop="datePublished">December 8, 2026</span>'))
        self.assertEqual(r[0]["published_at"],"2026-12-08",d)
        for h,tail in [('<time>December 8, 2026</time>',""),('<time itemprop="dateModified">December 8, 2026</time>',""),("",'<time itemprop="datePublished">December 8, 2026</time>')]:
            self.assertFalse(article_records(URL,html(h,tail))[0])
        self.assertFalse(article_records(URL,html('<span itemprop="datePublished">December 8, 2026</span><time pubdate datetime="2026-12-09"></time>'))[0])

    def test_actual_optimizely_candidate_recovered_from_supplied_index_link(self):
        # The artifact did not retain the index's link graph. The link is
        # injected from the previous actual article URL; this is not a claim
        # that the current live index contained it.
        record=DATA["optimizely_previous_record"];index=DATA["optimizely_current_record"]["source_url"];url=record["source_url"]
        vendor={"name":"Optimizely","segments":["Content Personalization"],"sources":[{"segment":"Content Personalization","url":index}]}
        host="www.optimizely.com"
        candidates=[{"url":url,"label":"December 9, 2026 – Model optimized for marketing"}]+[{"url":index+"/unrelated-news-item-"+str(i),"label":"Corporate recognition"} for i in range(12)]
        candidates.append({"url":"https://other.example/company/press/article","label":"December 9, 2026"})
        self.assertEqual(index_children(index,candidates,{host},START,END)[0]["url"],url)
        seen=[];presented=[];trace=[]
        def fetch(c,u,h):
            seen.append(u)
            return {"url":u,"text":"Captured source result","links":candidates if u==index else [],"feeds":[],
                    "evidence":[record] if u==url else [DATA["optimizely_current_record"]] if u==index else []}
        def facts(c,s,records,*args):
            presented.extend(r["evidence_id"] for r in records);return [],[]
        with patch("intel.hybrid.research_facts",side_effect=facts):
            run_vendor(vendor,START,END,None,{},{"alternatives":{},"news_index_sources":{"Optimizely":[index]},"max_planning_calls_per_vendor":0},[],trace,[],fetch=fetch,search=lambda *a:[])
        self.assertIn(record["evidence_id"],presented)
        self.assertIn(url,seen)
        self.assertNotIn("https://other.example/company/press/article",seen)

    def test_reviewed_out_of_scope_needs_independent_exclusion(self):
        h='<html><head><link rel="canonical" href="'+URL+'"><meta property="article:published_time" content="2026-12-08"></head><body><article><h1>Payroll System</h1><p>Payroll System changed the internal payroll approval form. This document explains internal finance approval procedures and employee reporting.</p><p>Commerce search is mentioned as a separate unrelated team, but nothing about search is changed. This article describes the payroll approval form and how the employee fills it out.</p></article></body></html>'
        rows,_=article_records(URL,h)
        self.assertTrue(rows)
        r=rows[0];s=evidence_spans(r);sid=next(x["id"] for x in s if "Payroll System changed" in x["text"])
        claims=[{"kind":"product","text":"Payroll System","span_ids":[sid]},{"kind":"change","text":"Payroll System changed the internal payroll approval form.","span_ids":[sid]}]
        for verified in (True,False):
            calls=[]
            def ask(system,prompt,cfg):
                kind=cfg["usage_kind"];calls.append(kind)
                p=json.loads(prompt)
                if kind=="fact_extraction": return json.dumps({"findings":[{"evidence_id":r["evidence_id"],"claims":claims}]})
                if kind=="fact_review": return json.dumps({"decisions":[{"claim_id":x["claim_id"],"accepted":True,"reason":"supported"} for x in p["claims"]]})
                if kind=="exclusion_assessment": return json.dumps({"reason_code":"outside_research_scope","reason":"Payroll approval form only","span_ids":[sid]})
                if kind=="exclusion_review": return json.dumps({"accepted":verified,"reason_code":"supported" if verified else "uncertain"})
                self.fail(kind)
            f,events=research_facts("Example","Adjacent Commerce Engineering",rows,START,END,{},ask)
            self.assertFalse(f)
            self.assertEqual(calls,["fact_extraction","fact_review","exclusion_assessment","exclusion_review"])
            coverage=next(x for x in events if x["stage"]=="extraction_coverage")
            self.assertEqual(coverage["verified_exclusion_records"],int(verified))
            self.assertEqual(coverage["unresolved_records"],int(not verified))
