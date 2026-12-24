import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from intel import publish
from test_readiness import fixture, VENDORS

class PublicationReadinessTests(unittest.TestCase):
    def test_approval_and_pipeline_are_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);site=root/"site";site.mkdir()
            (site/"vendors.json").write_text(json.dumps(VENDORS))
            (site/"updates.json").write_text("[]")
            inp=root/"reviewed.json"
            f=fixture()["findings"][0]
            f.update(company=VENDORS[0]["name"],segment=VENDORS[0]["segments"][0],
                     title="Fixture",summary="Fixture",architecture="Fixture",owner_value="Fixture",maturity="ga",published_at="2026-12-27",status="approved")
            d={"status":"approved","pipeline_stage":"reviewed-extraction","week_start":"2026-12-21","week_end":"2026-12-27","findings":[f]}
            with patch.object(publish,"ROOT",root),patch("sys.argv",["publish",str(inp),"--confirm-reviewed"]):
                for changes in ({"pipeline_stage":"reviewed-extraction"},{"pipeline_stage":"full","status":"draft"},{"pipeline_stage":"full","findings":[{**f,"status":"draft"}]},{"pipeline_stage":"full","findings":[{**f,"qualification":{}}]}):
                    inp.write_text(json.dumps({**d,**changes}))
                    with self.assertRaises(SystemExit):
                        publish.main()
                    self.assertEqual(json.loads((site/"updates.json").read_text()),[])
                inp.write_text(json.dumps({**d,"pipeline_stage":"full"}))
                publish.main()
                result=json.loads((site/"updates.json").read_text())
                self.assertEqual(len(result),1)
                self.assertEqual(result[0]["status"],"approved")
                self.assertNotIn("verified_claims",result[0])
                self.assertNotIn("qualification",result[0])

class PublicationIntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.site=self.root/"site";self.site.mkdir()
        (self.site/"vendors.json").write_text(json.dumps(VENDORS))
        self.seed([])
        patcher=patch.object(publish,"ROOT",self.root);patcher.start();self.addCleanup(patcher.stop)
    def seed(self,rows): (self.site/"updates.json").write_text(json.dumps(rows))
    def updates(self): return json.loads((self.site/"updates.json").read_text())
    def archive(self): return json.loads((self.site/"digests/2026-12-27.json").read_text())["findings"]
    def item(self,n,**changes):
        f=fixture()["findings"][n]
        f.update(company=VENDORS[0]["name"],segment=VENDORS[0]["segments"][0],title="Title "+str(n),summary="Summary",
                 architecture="Documented design",owner_value="Useful",maturity="ga",published_at="2026-12-27",status="approved")
        return {**f,**changes}
    def run_cli(self,*args):
        with patch("sys.argv",["publish",*args,"--confirm-reviewed"]): publish.main()
    def export(self,*items):
        path=self.root/"reviewed.json"
        path.write_text(json.dumps({"status":"approved","pipeline_stage":"full","week_start":"2026-12-21","week_end":"2026-12-27","findings":list(items)}))
        self.run_cli(str(path))
    def test_correction_updates_in_place_and_keeps_the_rest_of_the_week(self):
        self.export(self.item(0),self.item(1))
        self.export(self.item(0,title="Corrected"))
        self.assertEqual([x["title"] for x in self.updates()],["Corrected","Title 1"])
        self.assertEqual(self.archive(),self.updates())
    def test_rerun_with_new_id_does_not_duplicate(self):
        self.export(self.item(0));self.export(self.item(0,development_id="rerun"))
        self.assertEqual([x["id"] for x in self.updates()],["rerun"])
    def test_distinct_developments_from_one_source_are_kept(self):
        self.export(self.item(0));self.export(self.item(1))
        self.assertEqual(len(self.updates()),2)
    def test_same_title_in_one_export_is_not_overwritten(self):
        self.export(self.item(0,title="Same"),self.item(1,title="Same"))
        self.assertEqual([x["id"] for x in self.updates()],["0","1"])
        self.export(self.item(0,title="Same"),self.item(1,title="Same"))
        self.assertEqual([x["id"] for x in self.updates()],["0","1"])
    def test_legacy_record_is_adopted_only_when_unambiguous(self):
        legacy={k:v for k,v in publish.public_row(self.item(0)).items() if k!="id"}
        self.seed([legacy]);self.export(self.item(1))
        self.assertEqual([x["id"] for x in self.updates()],["1"])
        self.seed([legacy]);self.export(self.item(1),self.item(2))
        self.assertEqual(len(self.updates()),3)
    def test_retraction_removes_text_everywhere_and_blocks_republication(self):
        self.export(self.item(0),self.item(1))
        self.run_cli("--retract","0","--reason","Source corrected")
        row=self.updates()[0]
        self.assertEqual(row["status"],"retracted")
        self.assertFalse({"title","summary","architecture","owner_value"}&set(row))
        self.assertEqual([x["id"] for x in self.archive()],["1"])
        before=self.updates()
        for args in (("--retract","0","--reason","Again"),("--retract","missing","--reason","x"),("--retract","1"),()):
            with self.assertRaises(SystemExit): self.run_cli(*args)
        with self.assertRaises(SystemExit): self.export(self.item(0))
        self.assertEqual(self.updates(),before)
    def test_duplicate_ids_rejected_and_placeholders_omitted(self):
        with self.assertRaises(SystemExit): self.export(self.item(0),self.item(0))
        self.export(self.item(0,architecture=publish.NO_ARCHITECTURE,owner_value=publish.NO_OWNER_VALUE))
        self.assertFalse({"architecture","owner_value"}&set(self.updates()[0]))
