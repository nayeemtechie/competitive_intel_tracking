import unittest
from monitor.collector import redirect_target, RedirectBlocked

class RedirectTests(unittest.TestCase):
    def test_same_origin(self):
        self.assertEqual(redirect_target("https://changelog.algolia.com/a","/b"),"https://changelog.algolia.com/b")
    def test_vendor_alias(self):
        self.assertEqual(redirect_target("https://changelog.algolia.com/a","https://www.algolia.com/b"),"https://www.algolia.com/b")
    def test_untrusted(self):
        for target in ("http://www.algolia.com/b","https://evil.test/b","https://algolia.com.evil.test/b","https://user@algolia.com/b","https://algolia.com:444/b"):
            with self.assertRaises(RedirectBlocked):
                redirect_target("https://changelog.algolia.com/a",target)
    def test_diagnostic(self):
        from intel.research import diagnostic
        try:
            redirect_target("https://changelog.algolia.com/robots.txt","https://other.test/robots.txt?secret=hidden")
        except RedirectBlocked as exc:
            result=diagnostic(exc,"source_fetch")
            self.assertEqual(result["target_host"],"other.test")
            self.assertTrue(result["robots_request"])
            self.assertNotIn("hidden",str(result))
