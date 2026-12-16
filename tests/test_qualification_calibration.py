import json
import unittest
from pathlib import Path
from intel.qualification import qualify, consolidate_sources
from intel.qualification_evidence import gate
from test_qualification import fixture

ROOT=Path(__file__).resolve().parents[1]
CAPTURE=json.loads((ROOT/"tests/fixtures/qualification_calibration.json").read_text())
LABELS=json.loads((ROOT/"intel/qualification_labels.json").read_text())

class CalibrationTests(unittest.TestCase):
    def test_actual_captured_gate_all_labels(self):
        self.assertEqual(len(CAPTURE["findings"]),23)
        for f in CAPTURE["findings"]:
            with self.subTest(id=f["development_id"],title=f["title"]):
                result=gate(f,{})
                label=LABELS[f["development_id"]][0]
                self.assertEqual(result is None,label=="positive")
                if result:
                    self.assertTrue(set(result["examined_span_ids"])<={s["id"] for s in f["verified_evidence_spans"]})

    def test_overconfident_model_cannot_promote_actual_negatives(self):
        calls=[]
        def ask(system,payload,cfg):
            challenge=cfg["usage_kind"].startswith("qualification_challenge")
            calls.append((cfg["usage_kind"],cfg.get("model")))
            fields=cfg["response_schema"]["properties"]["decisions"]["properties"]
            result={}
            for x in json.loads(payload)["candidates"]:
                k=x["id"]; props=fields[k]["properties"]
                row={axis:"supported" for axis in ("novelty","relevance","attribution")}
                row.update({axis+"_ref":next(r for r in props[axis+"_ref"]["enum"] if r!="none") for axis in ("novelty","relevance","attribution")})
                if not challenge: row["kind"]="enhancement"
                result[k]=row
            return json.dumps({"decisions":result})
        qualified,held,_=qualify(CAPTURE["findings"],{"model":"first","qualification_challenger_model":"independent"},ask)
        self.assertEqual({x["development_id"] for x in qualified},{k for k,v in LABELS.items() if v[0]=="positive"})
        self.assertEqual(len(held),15)
        unique,dups=consolidate_sources(qualified)
        self.assertEqual((len(unique),len(dups)),(7,1))
        self.assertTrue(any(k.startswith("qualification_challenge") for k,m in calls))
        self.assertTrue(all(m=="independent" for k,m in calls if k.startswith("qualification_challenge")))

    def test_generalization_and_scope_profiles(self):
        # Synthetic counterfactuals test generic behavior, not additional
        # real-world regression labels.
        source="Introduced image search for product discovery using an image model."
        self.assertIsNone(gate(fixture("Other provider","Visual search",[(source,source)],"Search & Discovery"),{}))
        source="Announced a sovereign AI platform for government agencies."
        self.assertEqual(gate(fixture("Other provider","Government platform",[(source,source)]),{})["axis"],"relevance")
        source="The campaign follows a fixed path."
        self.assertEqual(gate(fixture("Other provider","Campaign",[(source,source)]),{})["axis"],"novelty")
        cfg={"qualification_scope_profiles":{"Other provider":{"Content Personalization":{"monitored_product_aliases":["Tracked Product"]}}}}
        unrelated="New feature for a sibling product."
        self.assertEqual(gate(fixture("Other provider","Sibling",[(unrelated,unrelated)]),cfg)["axis"],"attribution")
        linked="Added a connector that integrates with Tracked Product."
        self.assertIsNone(gate(fixture("Other provider","Connector",[(linked,linked)]),cfg))
        denied="New connector; not available in Tracked Product."
        self.assertEqual(gate(fixture("Other provider","Connector",[(denied,denied)]),cfg)["axis"],"attribution")
        maint="This release contains internal changes to improve reliability."
        self.assertIsNone(gate(fixture("Other provider","Search",[(maint,maint)],"Search & Discovery"),{}))
