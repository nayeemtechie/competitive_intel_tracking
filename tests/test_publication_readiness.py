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
