from tests_review_helper import mock_review
import unittest,json
from datetime import date,timedelta
from intel.benchmark import direct
from intel.discovery import article_key,rank_links,search_prompt
from intel.hybrid import ROOT
from intel.evidence import extract_records
class ComponentTests(unittest.TestCase):
    def test_locale_and_noise(self):
        base="https://www.algolia.com"
        rows=[{"url":base+p,"label":"Release"} for p in ["/de/blog/product/new-release","/blog/product/new-release","/lp/subscription-newsletter","/blog/engineering"]]
        self.assertEqual([r["url"] for r in rank_links(rows,{"www.algolia.com"})],[base+"/blog/product/new-release"])
    def test_dates(self):
        self.assertIn("after:2025-03-14 before:2025-03-22",search_prompt("Algolia",date(2025,3,15),date(2025,3,21),{"www.algolia.com"}))
    def test_direct_all_five(self):
        for c in json.loads((ROOT/"config/benchmarks.json").read_text()):
            with self.subTest(company=c["company"]):
                end=date.fromisoformat(c["date"]);start=end-timedelta(days=6)
                vendor={"name":c["company"],"segments":["Search & Discovery"],"sources":[{"url":c["url"]}]}
                def fetch(collector,url,hosts):
                    return {"url":url,"evidence":extract_records(url,c["markup"])}
                def ask(system,prompt,config):
                    data=json.loads(prompt)
                    if "evidence" in data:
                        return json.dumps([{"evidence_id":data["evidence"][0]["evidence_id"],"title":c["feature"],"summary":" ".join(c["keywords"]),"architecture":"Documented feature","owner_value":"Expected customer value","maturity":{"Algolia":"announced","Coveo":"announced","Bloomreach":"enhancement","Constructor":"unknown","Adobe Target":"enhancement"}[c["company"]]}])
                    return mock_review(data)
                row=direct(c,vendor,start,end,None,{},{"alternatives":{}},fetch,ask)
                self.assertTrue(row["accepted"],row)
                self.assertEqual(row["stages"]["evidence_review"],"passed")
                def empty(*a): return {"url":c["url"],"evidence":[]}
                row=direct(c,vendor,start,end,None,{},{"alternatives":{}},empty,ask)
                self.assertEqual(row["stages"]["date_extraction"],"miss")
                self.assertEqual(row["stages"]["analysis"],"not_run")
