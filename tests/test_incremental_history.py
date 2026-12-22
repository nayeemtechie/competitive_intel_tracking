import io
import json
import tempfile
import unittest
from datetime import date,timedelta
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError
from intel.history import History,evidence_fingerprint
from intel.hybrid import retrieve,run_vendor
from intel.articles import same_article
from intel.evidence import extract_records
from intel.discovery import clean_url

URL="https://docs.example.com/flutter-sdk-release-notes"
DAY=date(2026,12,22)
HTML='<html><body><main><h1>Flutter SDK release notes</h1><p>December 07, 2026</p><p>Raises the minimum Flutter version and updates the documented integration for customer engagement.</p><p>December 01, 2026</p><p>Earlier SDK update supports newer library versions.</p></main></body></html>'

class Response(io.BytesIO):
    def __init__(self,body,etag):
        super().__init__(body.encode());self.headers=Message();self.headers["Content-Type"]="text/html; charset=utf-8";self.headers["ETag"]=etag
    def geturl(self): return URL

class Collector:
    def __init__(self,mode): self.mode=mode;self.allowed=[];self.headers=[]
    def _allowed(self,url): self.allowed.append(url)
    def _open(self,url,headers,url_policy):
        self.headers.append(dict(headers));assert url_policy(url)
        if self.mode==304: raise HTTPError(url,304,"Not modified",{},None)
        if self.mode==403: raise HTTPError(url,403,"Forbidden",{},None)
        return Response(HTML if self.mode==200 else HTML.replace("minimum Flutter version","minimum Dart version"),'"v1"' if self.mode==200 else '"v2"')

class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"history.json"
    def test_fresh_304_changed_and_failure(self):
        h=History(self.path,DAY);c=Collector(200)
        original=retrieve(c,URL,{"docs.example.com"},history=h)
        h.save();h=History(self.path,DAY+timedelta(days=1))
        c=Collector(304);same=retrieve(c,URL,{"docs.example.com"},history=h)
        self.assertEqual(original,same);self.assertEqual(c.allowed,[URL]);self.assertEqual(c.headers[0]["If-None-Match"],'"v1"')
        self.assertEqual(h.metrics["not_modified"],1)
        changed=retrieve(Collector(201),URL,{"docs.example.com"},history=h)
        self.assertNotEqual(original,changed);self.assertEqual(h.metrics["changed_fingerprints"],1)
        with self.assertRaises(HTTPError):retrieve(Collector(403),URL,{"docs.example.com"},history=h)
        self.assertNotIn(URL,h.pages)
        with self.assertRaises(PermissionError):retrieve(Collector(304),URL,{"other.example.com"},history=h)
    def test_corruption_policy_expiry_reject_304(self):
        for cause in ("tamper","policy","expiry"):
            h=History(self.path,DAY);retrieve(Collector(200),URL,{"docs.example.com"},history=h)
            hosts={"docs.example.com"}
            if cause=="tamper": h.pages[URL]["page"]["text"]="tampered"
            if cause=="policy": hosts.add("other.example.com")
            if cause=="expiry": h.today+=timedelta(days=15)
            c=Collector(304)
            with self.assertRaises(HTTPError):retrieve(c,URL,hosts,history=h)
            self.assertNotIn("If-None-Match",c.headers[0])
    def test_date_hints_and_no_stale_fallback(self):
        h=History(self.path,DAY);r=extract_records(URL,HTML)[0]
        h.observe("Vendor","Content Personalization",[r],[{"evidence_id":r["evidence_id"]}]);h.save()
        h=History(self.path,DAY)
        start,end=date(2026,12,7),date(2026,12,13)
        self.assertEqual(h.candidates("Vendor","Content Personalization",start,end,lambda u:True)[0]["url"],URL)
        self.assertTrue(h.candidates("Vendor","Content Personalization",date(2026,12,14),date(2026,12,20),lambda u:True))
        self.assertFalse(h.candidates("Vendor","Content Personalization",date(2027,2,1),date(2027,2,7),lambda u:True))
        self.assertFalse(h.candidates("Vendor","Content Personalization",start,end,lambda u:False))
        root="https://docs.example.com/"
        vendor={"name":"Vendor","segments":["Content Personalization"],"sources":[{"segment":"Content Personalization","url":root}]}
        seen=[]
        def fetch(c,u,hosts):
            seen.append(u)
            if u==URL: raise PermissionError("Denied")
            return {"url":u,"text":"Root","links":[],"feeds":[],"evidence":[]}
        def ask(*args): self.fail("Stale evidence must never reach model")
        f,_,errors=run_vendor(vendor,start,end,None,{},{"alternatives":{},"max_planning_calls_per_vendor":0},[],[],[],ask,fetch,lambda *a:[],history=h)
        self.assertIn(URL,seen);self.assertFalse(f);self.assertTrue(errors)
    def test_exact_source_scope_heading_and_query_identity(self):
        rows=extract_records(URL,HTML)
        self.assertTrue(all(r["text"].startswith("Flutter SDK release notes") for r in rows))
        self.assertTrue(all("December" in r["date_quote"] for r in rows))
        self.assertNotEqual(evidence_fingerprint(rows[0]),evidence_fingerprint({**rows[0],"text":"changed"}))
        self.assertTrue(same_article(URL+"?a=1&b=2",URL+"?b=2&a=1"))
        self.assertFalse(same_article(URL+"?a=1&a=2",URL+"?a=2&a=1"))
        self.assertFalse(same_article(URL+"?a=1",URL+"?a=2"))
        self.assertFalse(same_article(URL,URL.replace("docs.example.com","evil.example.com")))
