import json
import unittest
from datetime import date
from intel.articles import article_records,prioritize_feed,engineering_record_valid
from intel.hybrid import parse_feed,run_vendor
from intel.facts import research_facts
from intel.engineering import ENGINEERING_SEGMENTS

URL="https://shopify.engineering/option-standardization"
# Actual baseline listing text and repeated historical dates from artifact
# 16180759594; HTML wrappers and positive article prose below are synthetic,
# because the original raw article HTML was not retained.
BASELINE_LISTING="Dec 4, 2026\nAI & Machine Learning\nTreeWalker: Avoiding redundant work across rows and trees"
BODY="<p>We tested machine learning models for commerce search ranking and evaluated the results against a baseline. The implementation uses product attributes and query signals to retrieve relevant products.</p><p>The engineering team documented the model serving pipeline and the evaluation procedure, including offline relevance measurements and a staged experiment.</p>"
def html(date_value="2026-12-04",extra="",url=URL):
    ld={"@type":"BlogPosting","url":url,"datePublished":date_value,"headline":"Commerce search ranking"}
    return '<html><head><link rel="canonical" href="'+URL+'"><script type="application/ld+json">'+json.dumps(ld)+'</script>'+extra+'</head><body><main><article><h1>Commerce search ranking</h1><div class="article-body">'+BODY+'</div><aside><p>Oct 5, 2022</p><p>Jul 26, 2023</p><p>Sep 11, 2023</p><p>Oct 18, 2023</p></aside></article></main></body></html>'
class ArticleTests(unittest.TestCase):
    def test_actual_listing_rejected(self):
        r,d=article_records("https://shopify.engineering/topics/ai-machine-learning","<main>"+BASELINE_LISTING+"</main>")
        self.assertFalse(r);self.assertEqual(d["page_type"],"listing")
        self.assertFalse(engineering_record_valid({"source_url":"https://shopify.engineering/topics/ai-machine-learning","text":BASELINE_LISTING}))
    def test_article_metadata_precedes_related_dates(self):
        r,d=article_records(URL,html())
        self.assertEqual(r[0]["published_at"],"2026-12-04",d)
        self.assertEqual(r[0]["date_origin"],"json_ld_publication")
        self.assertNotIn("2022",r[0]["text"])
        self.assertTrue(engineering_record_valid(r[0]))
    def test_conflict_rejected(self):
        r,d=article_records(URL,html(extra='<meta property="article:published_time" content="2026-12-02">'))
        self.assertFalse(r);self.assertIn("article_publication_date_conflict",d["issues"])
    def test_foreign_metadata_and_headline_rejected(self):
        r,d=article_records(URL,html(url="https://shopify.engineering/other"))
        self.assertFalse(r)
        r,d=article_records(URL,'<article><h1>TreeWalker</h1><time itemprop="datePublished" datetime="2026-12-04"></time></article>')
        self.assertFalse(r);self.assertIn("insufficient_article_prose",d["issues"])
    def test_atom_published_not_updated_and_rss(self):
        atom='<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Recent</title><link rel="self" href="/feed"/><link rel="alternate" href="/option-standardization"/><published>2026-12-04T10:00:00Z</published><updated>2026-12-07T10:00:00Z</updated></entry><entry><link href="/old"/><published>2026-11-01T00:00:00Z</published></entry><entry><link href="/unknown"/><updated>2026-12-05T00:00:00Z</updated></entry></feed>'
        rows=parse_feed(atom,"https://shopify.engineering/blog.atom",{"shopify.engineering"})
        self.assertEqual(rows[0]["url"],URL);self.assertEqual(rows[0]["published_at"],"2026-12-04")
        self.assertNotIn("published_at",rows[2])
        selected=prioritize_feed(rows,date(2026,12,1),date(2026,12,7))
        self.assertEqual([r["url"] for r in selected],[URL,"https://shopify.engineering/unknown"])
        rss='<rss><channel><item><link>'+URL+'</link><pubDate>Fri, 04 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>'
        self.assertEqual(parse_feed(rss,URL,{"shopify.engineering"})[0]["published_at"],"2026-12-04")
    def test_feed_first_skips_web_and_html(self):
        records,_=article_records(URL,html())
        vendor={"name":"Shopify Engineering","source_type":"engineering","segments":[ENGINEERING_SEGMENTS[1]],"sources":[{"segment":ENGINEERING_SEGMENTS[1],"url":"https://shopify.engineering/","kind":"html"},{"segment":ENGINEERING_SEGMENTS[1],"url":"https://shopify.engineering/blog.atom","kind":"atom"}]}
        seen=[];trace=[]
        def fetch(c,u,h):
            seen.append(u)
            if u.endswith(".atom"): return {"url":u,"text":"","ingestion":"xml_feed","links":[{"url":URL,"label":"Commerce search ranking","published_at":"2026-12-04"}],"feeds":[]}
            return {"url":u,"text":"article","ingestion":"html","links":[],"feeds":[],"evidence":records}
        def search(*args): self.fail("Web search should not be called")
        def ask(*args): return '{"findings":[]}'
        f,h,e=run_vendor(vendor,date(2026,12,1),date(2026,12,7),None,{},{"alternatives":{}},[],trace,[],ask,fetch,search)
        self.assertEqual(seen,["https://shopify.engineering/blog.atom",URL])
        self.assertFalse(e);self.assertTrue(any(x["stage"]=="web_search_skipped" for x in trace))
    def test_headline_cannot_reach_model(self):
        r={"evidence_id":"baseline","source_url":"https://shopify.engineering/topics/ai-machine-learning","published_at":"2026-12-04","date_quote":"Dec 4, 2026","date_origin":"visible_date_heading","text":BASELINE_LISTING}
        def ask(*args): self.fail("Listing reached extraction")
        f,e=research_facts("Shopify Engineering",ENGINEERING_SEGMENTS[1],[r],date(2026,12,1),date(2026,12,7),{},ask)
        self.assertFalse(f)
