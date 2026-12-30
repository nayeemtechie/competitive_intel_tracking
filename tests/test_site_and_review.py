import copy
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
from intel import build_site, editions, publish, review
from test_readiness import fixture, VENDORS

ROOT=Path(__file__).resolve().parents[1]

def row(**kw):
    return {"id":"a","slug":"a","company":"A","segment":"Search & Discovery","title":"T","summary":"Text","maturity":"ga","published_at":"2026-12-09","source_url":"https://a.example/x","status":"approved",**kw}

def story(**kw):
    return {"slug":"s","beat":"Payments","organization":"Org","headline":"Headline","summary":"Summary","why_it_matters":"Because","published_at":"2026-12-15","source_name":"Paper","source_url":"https://p.example/x","source_type":"press",**kw}

def paper(*stories,trends=(),start="2026-12-14",end="2026-12-20"):
    return {"week_start":start,"week_end":end,"trends":list(trends),"stories":list(stories)}

class EditionTests(unittest.TestCase):
    def check(self,edition,name="2026-12-20"): return editions.validate(edition,name)
    def test_valid_edition(self): self.check(paper(story(lead=True),story(slug="t")))
    def test_invalid_stories_are_rejected(self):
        for bad in ({"beat":"Gossip"},{"slug":"../x"},{"source_url":"http://p.example"},{"source_url":"javascript:alert(1)"},{"source_url":"https://u:p@p.example"},
                    {"published_at":"2026-12-21"},{"source_type":"checked"},{"summary":""},{"summary":"<b>x</b>"},{"why_it_matters":"See https://x.example"},
                    {"headline":"x"*91},{"lead":"yes"},{"status":"approved"}):
            with self.subTest(bad),self.assertRaises(ValueError): self.check(paper(story(**bad)))
        missing=story();del missing["source_name"]
        with self.assertRaises(ValueError): self.check(paper(missing))
    def test_week_leads_and_trends(self):
        with self.assertRaises(ValueError): self.check(paper(story(lead=True),story(slug="t",lead=True)))
        with self.assertRaises(ValueError): self.check(paper(story()),"2026-12-27")
        with self.assertRaises(ValueError): self.check(paper(story(),start="2026-12-15",end="2026-12-21"),"2026-12-21")
        with self.assertRaises(ValueError): self.check(paper(story(),trends=[{"title":"T","take":"One story is not a trend","stories":["s"]}]))

class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.site=Path(tmp.name)/"site";self.out=Path(tmp.name)/"dist";(self.site/"editions").mkdir(parents=True)
        (self.site/"vendors.json").write_text(json.dumps(VENDORS))
    def build(self,*rows,papers=()):
        (self.site/"updates.json").write_text(json.dumps(rows))
        for p in papers: (self.site/"editions"/(p["week_end"]+".json")).write_text(json.dumps(p))
        return build_site.build(self.site,self.out)
    def read(self,path): return (self.out/path).read_text()
    def test_the_list_of_tracked_organizations_is_never_published(self):
        build_site.build(out=self.out)
        self.assertFalse((self.out/"vendors.json").exists());self.assertFalse((self.out/"watchlist").exists())
        self.assertIn("/watchlist/* /about/ 301",self.read("_redirects"))
    def test_pages_feed_and_escaping(self):
        self.build(row(title="<script>x</script> & more",why_it_matters="Because <b>"),row(id="b",slug="b",published_at="2026-12-01"),{"id":"c","status":"retracted"})
        home=self.read("index.html")
        self.assertNotIn("<script>x",home);self.assertIn("&lt;script&gt;x",home);self.assertIn("Week of 7–13 Dec 2026",home)
        self.assertIn("Because &lt;b&gt;",self.read("d/a/index.html"));self.assertIn("Evidence checked",self.read("d/a/index.html"))
        self.assertEqual(len(ET.fromstring(self.read("feed.xml")).findall(".//item")),2)
        ET.fromstring(self.read("sitemap.xml"));self.assertTrue((self.out/"weeks/2026-12-13/index.html").is_file())
    def test_editions_merge_and_keep_their_own_source_label(self):
        trend={"title":"T","take":"Two stories","stories":["s","a"]}
        self.assertEqual(self.build(row(),papers=[paper(story(lead=True),trends=[trend])]),(2,2))
        self.assertIn("Press report",self.read("d/s/index.html"));self.assertNotIn("Evidence checked",self.read("d/s/index.html"))
        self.assertIn("Headline</a></h1>",self.read("index.html"))
    def test_order_labels_and_empty_site(self):
        rows=[row(id="1",slug="1",published_at="2026-12-10",priority="brief"),row(id="2",slug="2",published_at="2026-12-07",priority="lead"),row(id="3",slug="3",published_at="2026-12-14")]
        self.assertEqual([x["slug"] for x in build_site.collect(rows,[])],["3","2","1"])
        self.assertEqual(build_site.week_label(build_site.week_start("2027-01-01")),"Week of 28 Dec 2026–3 Jan 2027")
        self.assertEqual(self.build(),(0,0));self.assertIn("first edition",self.read("index.html"))
    def test_unsafe_or_conflicting_rows_fail_the_build(self):
        for bad in ({"source_url":"javascript:alert(1)"},{"slug":"../x"},{"slug":""}):
            with self.assertRaises(ValueError): self.build(row(**bad))
        with self.assertRaises(ValueError): self.build(row(),row(id="b"))
        with self.assertRaises(ValueError): self.build(row(slug="s"),papers=[paper(story())])
        with self.assertRaises(ValueError): self.build(papers=[paper(story(),trends=[{"title":"T","take":"x","stories":["s","gone"]}])])
    def test_custom_domain_sets_links_and_redirects_the_old_address(self):
        self.assertEqual(build_site.base_url(None),build_site.NETLIFY)
        for bad in ("http://x.example","https://x.example/path","https://u:p@x.example","x.example"):
            with self.assertRaises(ValueError): build_site.base_url(bad)
        with patch.object(build_site,"BASE",build_site.base_url("https://retail.example.com/")): self.build(row())
        self.assertIn('rel="canonical" href="https://retail.example.com/d/a/"',self.read("d/a/index.html"))
        self.assertTrue(self.read("_redirects").startswith(build_site.NETLIFY+"/* https://retail.example.com/:splat 301!\n"))
        with patch.object(build_site,"BASE",build_site.NETLIFY): self.build(row())
        self.assertNotIn("301!",self.read("_redirects"))
    def test_live_site_builds_without_broken_internal_links(self):
        self.assertGreater(build_site.build(out=self.out)[0],0)
        for page in self.out.rglob("*.html"):
            for link in re.findall(r'(?:href|src)="(/[^"#?]*)"',page.read_text()):
                target=self.out/link.strip("/")
                self.assertTrue((target/"index.html").is_file() if link.endswith("/") else target.is_file(),(page.name,link))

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
