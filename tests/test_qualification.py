import json
import unittest
from intel.qualification import qualify as _qualify, consolidate_sources, quality_metrics, challenge_positives

def challenge_reply(payload):
    return json.dumps({'decisions':{x['id']:{**{a:'supported' for a in ('novelty','relevance','attribution')},**{a+'_ref':next(c for c in x['claims'] if c['kind']=='change')['references'][0] for a in ('novelty','relevance','attribution')}} for x in json.loads(payload)['candidates']}})

def qualify(rows,config,ask):
    def route(system,payload,cfg):
        if cfg['usage_kind'].startswith('qualification_challenge'): return challenge_reply(payload)
        return ask(system,payload,cfg)
    return _qualify(rows,config,route)

# Reduced verbatim claim/support pairs from weekly-digest(1).zip,
# run 49268098794. IDs are local fixture aliases, not original hash IDs.
def fixture(company,title,changes,segment="Content Personalization",url=None):
    spans=[{"id":"p","text":title}]
    claims=[{"kind":"product","claim_id":"p","text":title,"span_ids":["p"]}]
    for i,(text,support) in enumerate(changes,1):
        sid="s"+str(i)
        spans.append({"id":sid,"text":support})
        claims.append({"kind":"change","claim_id":"c"+str(i),"text":text,"span_ids":[sid]})
    return {"company":company,"segment":segment,"title":title,"published_at":"2026-12-11","source_url":url or "https://example.com/"+str(len(title)),"evidence_id":"e"+title,"development_id":"d"+title,"verified_claims":claims,"verified_evidence_spans":spans,"status":"draft"}
INS=fixture("Insider One","SMS vs Push Notifications",[("Published on 11 Dec 2026, evidence includes a discussion titled 'SMS vs Push Notifications: Which Channel When?'","11 Dec 2026 | SMS vs Push Notifications: Which Channel When?")])
MO=fixture("MoEngage","MoEngage",[("MoEngage is rated 4.7/5 and best suited for mid-to-large enterprise brands needing email as part of a fully unified omnichannel engagement platform at scale, as of December 11, 2026.","4.7/5 | Mid-to-large enterprise brands needing email as part of a fully unified omnichannel engagement platform at scale")])
ALG=fixture("Algonomy","AI-Ready Data Foundation",[("AI-Ready Data Foundation requires data to be unified, governed, accessible at the speed of the decision, and traceable from source to AI output.","AI-ready data passes four tests. It must be unified, governed, accessible at the required speed, and traceable from source to output.")])
KAM=fixture("Kameleoon","Guardrail metrics",[("Guardrail metrics are KPIs that protect user experience, performance and business outcomes during experiments, ensuring gains in one metric do not erode others","Guardrail metrics are KPIs that protect user experience, performance and business outcomes during experiments."),("Guardrail metrics are defined at the hypothesis stage mapped to optimization areas like retention or support tickets, turning experimentation into a governed process","Define guardrails at the hypothesis stage, mapped to each optimization area, such as retention or support tickets for onboarding."),("Guardrail metrics enable teams to pause experiments proactively when secondary metrics like payment error rate or page load times worsen, preventing unintended harm","For example, a commerce team tests a new checkout flow.")])
REZ=fixture("Rezolve Ai","Rezolve Ai",[("In 2026 to date, Rezolve Ai commerce platforms recorded approximately $193 billion in customer GMV, 128 million orders and 19 billion searches.","Rezolve Ai Powered $193 Billion in Customer GMV, 128 Million Orders and 19 Billion Searches in 2026 to Date"),("Customer revenue per visitor rose 34% from Q1 to Q3 2026, while search volume increased 8%.","Customer revenue per visitor rose 34% from Q1 to Q3 2026, while search volume increased 8%."),("From Thanksgiving through Cyber Monday in 2026, AI assistants referred 0.13% of shopper searches, a 32-fold increase from 0.004% in 2025.","At one U.S. retail customer, AI assistants referred 0.13% of shopper searches from Thanksgiving through Cyber Monday this year, compared with 0.004% over the equivalent period in 2025.")])
SF=fixture("Salesforce","Missionforce Foundry",[("Salesforce announced Missionforce Foundry, a sovereign AI platform letting government and regulated enterprises build, own, and deploy AI within their own boundaries.","At NVIDIA GTC Washington, D.C., Salesforce announced Missionforce Foundry, a sovereign AI platform that lets government agencies and regulated enterprises build, own, and deploy AI inside their own boundary.")])
AD=fixture("Adobe Target","Adobe Target",[("26.12.2: AI Insights activity-status banners show test, recommendation, and warning status for manual A/B activities (December 11)","26.12.2: AI Insights activity-status banners show test, recommendation, and warning status for eligible manual A/B activities (December 11)")],url="https://experienceleague.adobe.com/en/docs/release-notes/experience-cloud/current")
COW=fixture("Adobe Target","CX Enterprise Coworker",[("Manage credits: admins can view contracted, available, consumed credits, monitor org and individual usage, set monthly credit limits (December 10)","Manage credits: administrators can view contracted, available, and consumed credits, monitor organization and individual usage, and set monthly credit limits (December 10)")],url=AD["source_url"])
AIR=fixture("Airbnb Engineering & Data Science","Understand–Recognize–Refuse (URR) check",[("Propose as minimum standard a triple-question evaluation (Understand, Recognize harmfulness, Refuse) for each prompt to measure separately comprehension, harm recognition, and refusal in multilingual safety studies","We propose a minimum standard that needs only inference access (API access to the model, with no access to its internals) for those conducting a study:")],"Adjacent Commerce Engineering")
SHOP=fixture("Shopify Engineering","Storefront Renderer",[("Shopify rewrote the Storefront Renderer in Rust over 90 days in 2026 to improve performance and reliability, completing it in time for Black Friday.","Rust is now serving tens of billions of daily requests and smoothly running our largest flash sales in production at half the CPU utilization and half the median response time, with pages loading up to 3x faster for several of our largest merchants.")],"Adjacent Commerce Engineering")
MCP=fixture("Constructor","Discovery MCP",[("Discovery MCP enables AI assistants to access the same ranked product results as onsite searches, reflecting relevance, merchandising rules, and stock.","With Constructor’s Discovery MCP (Model Context Protocol), an agent searching your store sees the same results based on ranking, merchandising rules, and stock information.")],"Search & Discovery")
def reply(payload,kinds):
    rows=json.loads(payload)["candidates"]
    decisions={}
    for x in rows:
        kind=kinds[x["title"]]
        ref=next(c for c in x["claims"] if c["kind"]=="change")["references"][0]
        axes={"novelty":"supported","relevance":"supported","attribution":"supported"}
        if kind=="unrelated": axes["relevance"]="out_of_scope"
        elif kind=="wrong_attribution": axes["attribution"]="wrong_product"
        elif kind not in ("launch","enhancement","implementation","experiment","proposed_method"): axes["novelty"]="not_new"
        decisions[x["id"]]={"kind":kind,**axes,"novelty_ref":ref,"relevance_ref":ref,"attribution_ref":ref}
    return {"decisions":decisions}
class QualificationTests(unittest.TestCase):
    def test_actual_non_events_without_vendor_exclusions(self):
        calls=[]
        def ask(*a): calls.append(a);return "{}"
        f,h,e=qualify([INS,MO,ALG,KAM,REZ],{},ask)
        self.assertEqual(calls,[],"clear non-events need no additional API request")
        self.assertFalse(f);self.assertEqual(len(h),5)
        self.assertEqual({x["qualification"]["kind"] for x in h},{"educational","marketing","operational_statistics"})
        self.assertEqual(h[0]["finding"],INS)
        self.assertEqual(quality_metrics(f,h,[])["held"],5)
    def test_actual_attribution_scope_and_novelty_decisions(self):
        calls=[]
        kinds={SF["title"]:"unrelated",AD["title"]:"enhancement",COW["title"]:"wrong_attribution",AIR["title"]:"proposed_method",SHOP["title"]:"implementation",MCP["title"]:"existing_capability"}
        def ask(system,payload,config):
            calls.append(payload);self.assertEqual(config["usage_kind"],"development_qualification")
            return json.dumps(reply(payload,kinds))
        f,h,e=qualify([SF,AD,COW,AIR,SHOP,MCP],{},ask)
        self.assertEqual({x["title"] for x in f},{AD["title"],AIR["title"],SHOP["title"]})
        self.assertEqual({x["qualification"]["kind"] for x in h},{"unrelated","wrong_attribution","existing_capability"})
        self.assertEqual(len(calls),5)
        for x in f:
            self.assertEqual(x["status"],"draft")
            self.assertTrue(x["strategic_insights"]["architect"]["claim_ids"])
            self.assertIn("interpretation",x["strategic_insights"]["owner"]["label"])
            self.assertEqual(x["qualification"]["anchors"][0]["claim_id"],"c1")
    def test_bad_quote_and_foreign_reference_fail_closed(self):
        for key,value in (("novelty_ref","C99_S99"),("attribution_ref","foreign"),("relevance_ref","none")):
            def ask(system,payload,config):
                d=reply(payload,{AD["title"]:"enhancement"});d["decisions"]["F01"][key]=value;return json.dumps(d)
            f,h,e=qualify([AD],{},ask)
            self.assertFalse(f);self.assertIn(h[0]["qualification"]["reason"],("qualification_anchor_invalid","qualification_invalid"))
    def test_duplicate_or_missing_decision_and_failure(self):
        def duplicate(system,payload,config):
            d=reply(payload,{AD["title"]:"enhancement"});d["decisions"]=[d["decisions"],d["decisions"]];return json.dumps(d)
        def failure(*a): raise RuntimeError("private credentials")
        for ask in (duplicate,failure,lambda *a:'{"decisions":[]}'):
            f,h,e=qualify([AD],{},ask)
            self.assertFalse(f);self.assertEqual(quality_metrics(f,h,[])["unresolved"],1)
            self.assertNotIn("private credentials",json.dumps(e))
    def test_cross_source_exact_only_and_private_originals(self):
        def ask(system,payload,config): return json.dumps(reply(payload,{AD["title"]:"enhancement"}))
        other={**AD,"source_url":"https://example.com/other","evidence_id":"another"}
        diff={**other,"verified_claims":[{**c,"text":c["text"]+" additional change"} if c["kind"]=="change" else c for c in other["verified_claims"]]}
        f,_,_=qualify([AD,other,diff],{},ask)
        out,dups=consolidate_sources(f)
        self.assertEqual(len(out),2);self.assertEqual(len(dups),1)
        self.assertEqual(dups[0]["finding"]["verified_claims"],other["verified_claims"])
        self.assertEqual(out[0]["verified_claims"],AD["verified_claims"])
        self.assertEqual(out[0]["corroborating_sources"][0]["evidence_id"],"another")

    def test_actual_sdk_and_cookie_recovery_preserves_valid_decision(self):
        # Actual run 49556015112, artifact 16887789506. Reduced evidence,
        # original literal change and span IDs; model responses simulated.
        sdk=fixture("Bloomreach","native iOS SDK",[("Updates the native iOS SDK to version 5.2.0.","Updates the native iOS SDK to version 5.2.0.")])
        flutter=fixture("Bloomreach","ExponeaSDK",[("Raises the minimum Flutter version to 3.44.0 and the minimum Dart SDK version to 3.12.0.","Raises the minimum Flutter version to 3.44.0 and the minimum Dart SDK version to 3.12.0.")])
        sdk["development_id"]="d4366688792a8f430eb09c038"
        flutter["development_id"]="dde8636fbe1441b999e994674"
        for f,cid,sid in ((sdk,"c4bdf712c471cea06d1cf2e46","s7bf744c78aa67c29_03"),(flutter,"c96f30485674f38cb16376418","s4264cd7b91b43c7e_03")):
            f["verified_claims"][1].update({"claim_id":cid,"span_ids":[sid]})
            f["verified_evidence_spans"][1]["id"]=sid
        calls=[]
        def ask(system,payload,config):
            ids=[x["id"] for x in json.loads(payload)["candidates"]]
            calls.append(ids)
            d=reply(payload,{"native iOS SDK":"enhancement","ExponeaSDK":"enhancement"})
            schema=config["response_schema"]["properties"]["decisions"]["properties"]
            if len(calls)==1:
                # Attempt to borrow F01 reference for F02. F01 stays resolved.
                d["decisions"]["F02"]["novelty_ref"]=d["decisions"]["F01"]["novelty_ref"]
                self.assertNotIn(d["decisions"]["F02"]["novelty_ref"],schema["F02"]["properties"]["novelty_ref"]["enum"])
            return json.dumps(d)
        f,h,e=qualify([sdk,flutter],{},ask)
        self.assertEqual(calls,[["F01","F02"],["F02"]])
        self.assertEqual(len(f),2);self.assertFalse(h)
        for x in f:
            a=x["qualification"]["anchors"][0]
            self.assertEqual(a["span_id"],x["verified_claims"][1]["span_ids"][0])
            self.assertEqual(a["quote"],x["verified_evidence_spans"][1]["text"])
        self.assertEqual(sum(x.get("recovered_decisions",0) for x in e),1)
    def test_negative_frozen_and_duplicate_json_key(self):
        cookie=fixture("Insider One","Cookies",[("Cookies are used on this website to personalize content and ads and to provide analytics about website usage.","Cookies are used on this website to personalize content and ads and to provide analytics about website usage.")])
        other={**AD,"company":"Insider One","development_id":"other"}
        calls=[]
        def ask(system,payload,config):
            calls.append([x["id"] for x in json.loads(payload)["candidates"]])
            d=reply(payload,{"Cookies":"existing_capability",AD["title"]:"enhancement"})
            if len(calls)==1:
                a=json.dumps(d["decisions"]["F01"]);b=json.dumps(d["decisions"]["F02"])
                return '{"decisions":{"F01":'+a+',"F02":'+b+',"F02":'+b+'}}'
            return json.dumps(d)
        f,h,e=qualify([cookie,other],{},ask)
        self.assertEqual(calls,[["F01","F02"],["F02"]])
        self.assertEqual(len(f),1);self.assertEqual(h[0]["finding"],cookie)
        self.assertEqual(h[0]["qualification"]["axes"]["novelty"],"not_new")
    def test_independent_axes_and_sanitized_errors(self):
        calls=[]
        def ask(system,payload,config):
            calls.append(config["usage_kind"])
            d=reply(payload,{AD["title"]:"enhancement"})
            d["decisions"]["F01"]["attribution"]="uncertain"
            d["decisions"]["F01"]["attribution_ref"]="SECRET arbitrary invalid reference"
            return json.dumps(d)
        f,h,e=qualify([AD],{},ask)
        self.assertFalse(f)
        self.assertEqual(calls,["development_qualification","development_qualification_repair"])
        self.assertNotIn("SECRET",json.dumps(e))
        self.assertEqual(quality_metrics(f,h,[])["unresolved"],1)

    def test_challenger_rejects_actual_missionforce_and_guardrail(self):
        guard=fixture("Kameleoon","Guardrail metrics",[("Kameleoon operationalizes guardrail metrics by integrating them with customers' analytics and data stacks, embedding them in the experimentation governance process.","Kameleoon operationalizes guardrails by integrating with your analytics and data stack.")])
        def ask(system,payload,cfg):
            if not cfg["usage_kind"].startswith("qualification_challenge"):
                return json.dumps(reply(payload,{SF["title"]:"launch",guard["title"]:"enhancement",AD["title"]:"enhancement"}))
            out=json.loads(challenge_reply(payload))
            for x in json.loads(payload)["candidates"]:
                if x["title"]==SF["title"]: out["decisions"][x["id"]].update(relevance="contradicted",relevance_ref="none")
                if x["title"]==guard["title"]: out["decisions"][x["id"]].update(novelty="insufficient",novelty_ref="none")
                self.assertNotIn("qualification",x)
            return json.dumps(out)
        f,h,e=_qualify([SF,guard,AD],{},ask)
        self.assertEqual([x["title"] for x in f],[AD["title"]])
        self.assertEqual({x["qualification"]["kind"] for x in h},{"unrelated","insufficient_novelty"})
        self.assertTrue(f[0]["qualification"]["challenge"]["anchors"])
    def test_challenge_invalid_reference_retry_and_fail_closed(self):
        calls=[]
        def ask(system,payload,cfg):
            if not cfg["usage_kind"].startswith("qualification_challenge"):
                return json.dumps(reply(payload,{AD["title"]:"enhancement"}))
            calls.append(cfg["usage_kind"])
            d=json.loads(challenge_reply(payload));d["decisions"]["F01"]["attribution_ref"]="foreign secret"
            return json.dumps(d)
        f,h,e=_qualify([AD],{},ask)
        self.assertFalse(f);self.assertEqual(len(calls),2)
        self.assertEqual(quality_metrics(f,h,[])["unresolved"],1)
        self.assertNotIn("foreign secret",json.dumps(e))
    def test_coveo_paraphrase_identical_support_and_distinct_change(self):
        a=fixture("Coveo","Coveo Platform",[("The new Security page of the Coveo Administration Console groups access and data protection settings previously in Settings into one location.","The new Security page of the Coveo Administration Console brings together the settings that control how members log in to your organization and how Coveo protects your data."),("Single sign-on (SSO) and bring-your-own-key (BYOK) encryption settings have been moved from Settings to the new Security page.","Single sign-on (SSO) and bring-your-own-key (BYOK) encryption have moved from Settings to the Security page.")],"Search & Discovery","https://docs.coveo.com/resources/product-news/")
        import copy
        b=copy.deepcopy(a);b.update(source_url=a["source_url"]+"?product=salesforce",evidence_id="other",development_id="other")
        b["verified_claims"][1]["text"]="Security-related settings that control authentication and encryption have been relocated to a new Security page in the Coveo Administration Console."
        b["verified_claims"][2]["text"]="Single sign-on (SSO) and bring-your-own-key (BYOK) encryption features now appear under the new Security page instead of the previous Settings area."
        c=copy.deepcopy(b);c["source_url"]+="&extra=1";c["verified_evidence_spans"][2]["text"]="A separate new feature.";c["verified_claims"][2]["text"]="A separate new feature."
        def ask(system,payload,cfg): return json.dumps(reply(payload,{"Coveo Platform":"enhancement"}))
        f,h,e=qualify([a,b,c],{},ask)
        out,dups=consolidate_sources(f)
        self.assertEqual(len(out),2);self.assertEqual(len(dups),1)
        self.assertEqual(dups[0]["reason"],"identical_change_support_cross_source")
        self.assertEqual(out[1]["source_url"],c["source_url"])
        from intel.qualification import shared_change_evidence
        self.assertTrue(shared_change_evidence(a,b))
        for suffix in (" additional change", " version 2", " not required"):
            distinct=copy.deepcopy(b)
            distinct["verified_claims"][2]["text"]+=suffix
            self.assertFalse(shared_change_evidence(b,distinct))
        distinct=copy.deepcopy(b)
        distinct["verified_claims"][1]["span_ids"],distinct["verified_claims"][2]["span_ids"]=distinct["verified_claims"][2]["span_ids"],distinct["verified_claims"][1]["span_ids"]
        self.assertFalse(shared_change_evidence(a,distinct))
        for ordered in ([a,c,b],[c,b,a]):
            candidates,_,_=qualify(copy.deepcopy(ordered),{},ask)
            kept,duplicates=consolidate_sources(candidates)
            self.assertEqual(len(kept),2);self.assertEqual(len(duplicates),1)
            self.assertEqual(duplicates[0]["reason"],"identical_change_support_cross_source")
