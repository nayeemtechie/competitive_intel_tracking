import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
from intel import build_site, publish, review
from test_readiness import fixture, VENDORS

ROOT=Path(__file__).resolve().parents[1]

def row(**kw):
    return {"id":"a","slug":"a","company":"A","segment":"S","title":"T","summary":"Text","maturity":"ga","published_at":"2026-12-09","source_url":"https://a.example/x","status":"approved",**kw}

class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.site=Path(tmp.name)/"site";self.out=Path(tmp.name)/"dist";self.site.mkdir()
        (self.site/"index.html").write_text((ROOT/"site/index.html").read_text())
    def build(self,*rows):
        (self.site/"updates.json").write_text(json.dumps(rows))
        return build_site.build(self.site,self.out)
    def test_pages_feed_and_escaping(self):
        self.build(row(title="<script>x</script> & more",why_it_matters="Because <b>"),row(id="b",slug="b",published_at="2026-12-01"),{"id":"c","status":"retracted"})
        home=(self.out/"index.html").read_text()
        self.assertNotIn("<script>x",home);self.assertIn("&lt;script&gt;x",home)
        self.assertIn('href="/d/a/"',home);self.assertIn("Week of 7–13 Dec 2026",home)
        self.assertTrue((self.out/"weeks/2026-12-13/index.html").is_file())
        self.assertIn("Because &lt;b&gt;",(self.out/"d/a/index.html").read_text())
        self.assertEqual(len(ET.fromstring((self.out/"feed.xml").read_text()).findall(".//item")),2)
        ET.fromstring((self.out/"sitemap.xml").read_text())
    def test_order_week_labels_and_empty_site(self):
        rows=[row(id="1",published_at="2026-12-10",priority="brief"),row(id="2",published_at="2026-12-07",priority="lead"),row(id="3",published_at="2026-12-14")]
        self.assertEqual([x["id"] for x in build_site.ordered(rows)],["3","2","1"])
        self.assertEqual(build_site.week_label(build_site.week_start("2027-01-01")),"Week of 28 Dec 2026–3 Jan 2027")
        self.assertEqual(self.build(),(0,0))
    def test_unsafe_rows_fail_the_build(self):
        for bad in ({"source_url":"javascript:alert(1)"},{"slug":"../x"},{"slug":""}):
            with self.assertRaises(ValueError): self.build(row(**bad))
        with self.assertRaises(ValueError): self.build(row(),row(id="b"))
    def test_live_site_builds(self):
        self.assertGreater(build_site.build(out=self.out)[0],0)

class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.folder=self.root/"digest";self.folder.mkdir();(self.root/"site").mkdir()
        (self.root/"site/vendors.json").write_text(json.dumps(VENDORS));(self.root/"site/updates.json").write_text("[]")
        d=fixture();d["findings"]=d["findings"][:2]
        for f in d["findings"]: f.update(company=VENDORS[0]["name"],segment=VENDORS[0]["segments"][0],title="Product",summary="Changed",architecture=publish.NO_ARCHITECTURE,owner_value=publish.NO_OWNER_VALUE,maturity="ga",published_at="2026-12-27")
        (self.folder/"weekly-digest.json").write_text(json.dumps(d))
        (self.folder/"source-health.json").write_text(json.dumps([{"company":"Blocked","status":"error"},{"company":"Feed","feed_entries":3},{"company":"Dated","extracted_dates":["2026-12-01"]}]))
        for module in (publish,review):
            p=patch.object(module,"ROOT",self.root);p.start();self.addCleanup(p.stop)
        self.sheet=review.prepare(self.folder)
    def decide(self,**kw):
        s=copy.deepcopy(self.sheet)
        s["developments"][0].update({"decision":"publish","title":"Real headline","why_it_matters":"My view","priority":"lead",**kw});s["developments"][1]["decision"]="skip"
        return s
    def test_sheet_is_clean_and_reports_unreadable_vendors(self):
        self.assertEqual(self.sheet["unreadable_sources"],["Blocked"])
        self.assertEqual(self.sheet["developments"][0]["architecture"],"")
    def test_incomplete_or_foreign_sheets_are_rejected(self):
        bad=[self.sheet,self.decide(why_it_matters=" "),self.decide(decision="skip"),{**self.decide(),"digest_sha256":"x"}]
        short=self.decide();short["developments"].pop();bad.append(short)
        two=self.decide();two["developments"][1].update(decision="publish",why_it_matters="x",priority="lead");bad.append(two)
        for s in bad:
            with self.assertRaises(ValueError): review.apply(self.folder,s)
    def test_apply_publishes_and_editorial_fields_survive_reexport(self):
        path=self.root/"sheet.json";path.write_text(json.dumps(self.decide()))
        with patch("sys.argv",["review","apply",str(self.folder),str(path),"--confirm-reviewed"]): review.main()
        rows=json.loads((self.root/"site/updates.json").read_text())
        self.assertEqual([(x["title"],x["why_it_matters"],x["priority"]) for x in rows],[("Real headline","My view","lead")])
        self.assertNotIn("verified_claims",rows[0]);slug=rows[0]["slug"]
        merged,_=publish.merge(rows,[{k:v for k,v in {**rows[0],"title":"Corrected"}.items() if k not in publish.EDITORIAL}])
        self.assertEqual((merged[0]["slug"],merged[0]["why_it_matters"],merged[0]["title"]),(slug,"My view","Corrected"))
        path.write_text(json.dumps(self.decide(priority="huge")))
        with patch("sys.argv",["review","apply",str(self.folder),str(path),"--confirm-reviewed"]),self.assertRaises(SystemExit): review.main()
