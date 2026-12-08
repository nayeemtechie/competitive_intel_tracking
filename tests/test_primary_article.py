import json
import unittest
from datetime import date
from intel.articles import article_records
from intel.hybrid import run_vendor
from intel.engineering import ENGINEERING_SEGMENTS
from test_articles import URL,BODY,html

# Synthetic DOM reproduces the baseline failure class, not actual Shopify HTML.
# Actual run 48099234652 supplied these URLs and feed dates, not raw HTML.
BASELINE=[
("bfcm-war-room","2026-12-04"),("option-standardization","2026-12-04"),
("bfcm-skate-game","2026-12-02"),("treewalker","2026-12-02"),("webmcp","2026-12-01")]
def page(body,ld=None):
    return '<html><head><link rel="canonical" href="'+URL+'"><meta property="article:published_time" content="2026-12-04">'+('<script type="application/ld+json">'+json.dumps(ld)+'</script>' if ld else '')+'</head><body><main>'+body+'</main></body></html>'
PRIMARY='<article><h1>Commerce search ranking</h1><div class="article-body">'+BODY+'</div></article>'
CARD='<article><h2>Related article</h2><time itemprop="datePublished" datetime="2022-10-05"></time><p>Short recommendation</p></article>'
class PrimaryArticleTests(unittest.TestCase):
    def test_primary_with_related_articles_and_anonymous_collection(self):
        r,d=article_records(URL,page(PRIMARY+CARD+CARD,{"@type":"ItemList","itemListElement":[]}))
        self.assertEqual(len(r),1,d)
        self.assertEqual(r[0]["published_at"],"2026-12-04")
        self.assertNotIn("Related article",r[0]["text"])
        self.assertEqual(d["classification"]["secondary_collection_nodes"],1)
        self.assertEqual(d["classification"]["article_elements"],3)
    def test_primary_collection_rejected(self):
        r,d=article_records(URL,page(PRIMARY,{"@type":"CollectionPage","url":URL}))
        self.assertFalse(r);self.assertEqual(d["page_type"],"listing")
    def test_ambiguous_substantive_articles_rejected(self):
        r,d=article_records(URL,page(PRIMARY+PRIMARY.replace("Commerce search ranking","Other system")))
        self.assertFalse(r);self.assertIn("ambiguous_primary_article",d["issues"])
    def test_date_metadata_scoped_to_primary(self):
        other=CARD.replace("<p>Short recommendation</p>",'<meta itemprop="datePublished" content="2023-07-26"><p>Short recommendation</p>')
        r,d=article_records(URL,page(PRIMARY+other))
        self.assertEqual(len(r),1,d)
        self.assertEqual({x["date"] for x in d["date_candidates"]},{"2026-12-04"})
    def test_structural_fixture_no_raw_attributes_or_text(self):
        r,d=article_records(URL,page(PRIMARY.replace("article-body",'article-body" data-token="SECRET').replace("Commerce search ranking","PRIVATE TITLE")))
        fixture=json.dumps(d["structural_fixture"])
        self.assertNotIn("SECRET",fixture);self.assertNotIn("PRIVATE TITLE",fixture)
        self.assertLessEqual(len(d["structural_fixture"]["nodes"]),100)
    def test_known_feed_parse_failures_skip_web_and_report_coverage(self):
        vendor={"name":"Shopify Engineering","source_type":"engineering","segments":[ENGINEERING_SEGMENTS[1]],"sources":[{"segment":ENGINEERING_SEGMENTS[1],"url":"https://shopify.engineering/","kind":"html"},{"segment":ENGINEERING_SEGMENTS[1],"url":"https://shopify.engineering/blog.atom","kind":"atom"}]}
        trace=[];seen=[]
        def fetch(c,u,h):
            seen.append(u)
            if u.endswith(".atom"): return {"url":u,"text":"","ingestion":"xml_feed","links":[{"url":"https://shopify.engineering/"+slug,"label":slug,"published_at":d} for slug,d in BASELINE],"feeds":[]}
            return {"url":u,"text":"retrieved content","ingestion":"html","links":[],"feeds":[],"evidence":[],"article_diagnostics":{"issues":["listing_structure"]}}
        def search(*args): self.fail("known parse failures must not trigger search")
        def ask(*args): self.fail("invalid articles must not reach extraction")
        f,h,e=run_vendor(vendor,date(2026,12,1),date(2026,12,7),None,{},{"alternatives":{}},[],trace,[],ask,fetch,search)
        self.assertFalse(f);self.assertFalse(e)
        coverage=next(x for x in trace if x["stage"]=="evidence_coverage")
        self.assertEqual(coverage["status"],"evidence_unavailable")
        self.assertEqual(coverage["attempted_articles"],5)
        self.assertEqual(coverage["failed_articles"],5)
        self.assertEqual(next(x for x in trace if x["stage"]=="web_search_skipped")["reason"],"known_dated_candidates_failed_parsing")
