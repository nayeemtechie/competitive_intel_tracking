"""Artifact-derived and synthetic counterexamples for observational research."""
import json
import unittest
from pathlib import Path
from intel.qualification import qualify,consolidate_sources,quality_metrics
from intel.qualification_evidence import gate,observational_research
from test_qualification import fixture

ROOT=Path(__file__).resolve().parents[1]
CAPTURE=json.loads((ROOT/"tests/fixtures/qualification_weekly_20261213.json").read_text())
LABELS=json.loads((ROOT/"intel/weekly_qualification_labels.json").read_text())
ROWS=CAPTURE["findings"]

def optimistic(system,payload,cfg):
    """Simulate a model accepting every candidate, using allowed aliases."""
    fields=cfg["response_schema"]["properties"]["decisions"]["properties"]
    challenge=cfg["usage_kind"].startswith("qualification_challenge")
    rows={}
    for item in json.loads(payload)["candidates"]:
        k=item["id"];props=fields[k]["properties"]
        row={axis:"supported" for axis in ("novelty","relevance","attribution")}
        row.update({axis+"_ref":next(ref for ref in props[axis+"_ref"]["enum"] if ref!="none") for axis in ("novelty","relevance","attribution")})
        if not challenge: row["kind"]="experiment"
        rows[k]=row
    return json.dumps({"decisions":rows})

class ResearchClassificationTests(unittest.TestCase):
    def test_actual_survey_held_without_model_call(self):
        self.assertEqual(CAPTURE["artifact_id"],17039376484)
        self.assertEqual(set(LABELS),{f["development_id"] for f in ROWS})
        survey=next(f for f in ROWS if f["development_id"]=="d1122a3cb45862f2b928ae8c6")
        def forbidden(*args): self.fail("survey-only candidate must not incur paid qualification")
        accepted,held,events=qualify([survey],{},forbidden)
        self.assertFalse(accepted)
        q=held[0]["qualification"]
        self.assertEqual(q["kind"],"research_observation")
        self.assertEqual(q["reason"],"source_observational_research_not_development")
        self.assertIn("s87084de18cd40ef5_12",q["evidence_gate"]["methodology_span_ids"])
        self.assertIn("s87084de18cd40ef5_10",q["evidence_gate"]["observation_span_ids"])
        self.assertEqual(held[0]["finding"],survey)
        self.assertEqual(quality_metrics(accepted,held,[])["unresolved"],0)

    def test_all_actual_positive_claim_sets_remain_eligible(self):
        positives=[f for f in ROWS if LABELS[f["development_id"]][0]=="positive"]
        self.assertEqual(len(positives),8)
        for f in positives:
            with self.subTest(title=f["title"]):
                self.assertIsNone(observational_research(f))
                self.assertIsNone(gate(f,{}))
        accepted,held,events=qualify(positives,{},optimistic)
        self.assertFalse(held)
        self.assertEqual(len(accepted),8)
        unique,dups=consolidate_sources(accepted)
        self.assertEqual((len(unique),len(dups)),(7,1))
        self.assertEqual(dups[0]["finding"]["company"],"Coveo")
        self.assertTrue(all(f["qualification"]["challenge"]["axes"]["novelty"]=="supported" for f in unique))

    def test_generic_research_and_intervention_counterexamples(self):
        # Unrelated fictional provider: no vendor or title exclusions.
        def make(text,claim=None,segment="Content Personalization"):
            return fixture("Example provider","Personalization",[(claim or text,text)],segment)
        survey="We surveyed 300 customers. Customers estimate that 65% of their work can be reused. Half say their systems are already deployed."
        self.assertEqual(observational_research(make(survey))["kind"],"research_observation")
        poll="We polled 500 leaders. Leaders say their recommendation platforms are built into shared systems."
        self.assertEqual(observational_research(make(poll))["kind"],"research_observation")
        experimental="We randomly assigned 300 shoppers to two recommendation algorithms. We measured clickthrough and surveyed 300 participants. Participants reported satisfaction."
        self.assertIsNone(observational_research(make(experimental)))
        self.assertIsNone(gate(make(experimental),{}))
        release="We launched a new recommendation API. We surveyed 300 users. Users reported improved satisfaction."
        self.assertIsNone(observational_research(make(release)))
        self.assertIsNone(gate(make(release),{}))
        # Survey as product functionality, not respondent statistics.
        feature="This release adds survey templates and A/B test targeting."
        self.assertIsNone(observational_research(make(feature)))
        self.assertIsNone(gate(make(feature),{}))
        # A genuinely separate implementation should not be suppressed because
        # another claim discusses a survey. Ordinary semantic review still applies.
        mixed=fixture("Example provider","Personalization",[(survey,survey),("We implemented a ranking model.","We implemented a ranking model.")])
        self.assertIsNone(observational_research(mixed))
        # Proposed engineering method remains eligible in engineering scope.
        proposed="We propose a new algorithm for evaluation."
        self.assertIsNone(gate(make(proposed,segment="Adjacent Commerce Engineering"),{}))

if __name__=="__main__": unittest.main()
