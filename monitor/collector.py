"""Bounded, robots-aware collection of public HTML sources."""
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser
import re
import time

USER_AGENT = "CommerceProductRadar/0.1"
MAX_BYTES = 2_000_000

# Exact, reviewed vendor aliases only. Never infer trust from a hostname suffix.
REDIRECT_GROUPS = (frozenset({"changelog.algolia.com", "www.algolia.com", "algolia.com"}),)

class RedirectBlocked(ValueError):
    def __init__(self, source, target):
        super().__init__("Cross-origin or non-HTTPS redirect; validate canonical URL")
        self.source_host = source.hostname
        self.target_host = target.hostname
        self.target_scheme = target.scheme if target.scheme in ("http","https") else "other"
        self.robots_request = source.path == "/robots.txt"

class SameOriginRedirect(HTTPRedirectHandler):
    # Collector follows approved redirects explicitly so each hop receives a robots check.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def redirect_target(url, location):
    from urllib.parse import urljoin
    old, new = urlsplit(url), urlsplit(urljoin(url, location))
    trusted = new.hostname == old.hostname or any(
        old.hostname in group and new.hostname in group for group in REDIRECT_GROUPS)
    if (new.scheme != "https" or not trusted or not new.hostname or new.username or
            new.password or new.port not in (None,443)):
        raise RedirectBlocked(old,new)
    return new.geturl()

class TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "footer", "header", "svg", "template"}
    BLOCK = {"p", "div", "section", "article", "li", "h1", "h2", "h3", "h4", "h5", "br", "tr"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.hidden.append(tag)
        if not self.hidden and tag in self.BLOCK:
            self.parts.append("\n")
    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()
        if not self.hidden and tag in self.BLOCK:
            self.parts.append("\n")
    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)
    def normalized(self):
        return "\n".join(line for line in
                         (re.sub(r"\s+", " ", x).strip() for x in "".join(self.parts).splitlines())
                         if line)

def normalize_html(html):
    parser = TextExtractor()
    parser.feed(html)
    return parser.normalized()

@dataclass(frozen=True)
class FetchResult:
    text: str | None
    etag: str | None = None
    last_modified: str | None = None
    not_modified: bool = False

class Collector:
    def __init__(self, timeout=20):
        self.timeout = timeout
        self.opener = build_opener(SameOriginRedirect())
        self.robots = {}
        self.last_request = {}
    def _open_once(self, url, headers=None):
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.port not in (None, 443):
            raise ValueError("Only configured public HTTPS sources on port 443 are supported")
        host = parts.netloc
        delay = max(2, self.robots.get(host, (None, 2))[1])
        time.sleep(max(0, delay - (time.monotonic() - self.last_request.get(host, 0))))
        self.last_request[host] = time.monotonic()
        return self.opener.open(Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})}), timeout=self.timeout)
    def _open(self, url, headers=None, robots_request=False, url_policy=None):
        if url_policy is not None and not robots_request and not url_policy(url):
            raise PermissionError("URL outside source publication scope")
        for hop in range(6):
            try:
                return self._open_once(url, headers)
            except HTTPError as exc:
                if exc.code not in (301,302,303,307,308) or not exc.headers.get("Location"):
                    raise
                with exc:
                    target = redirect_target(url, exc.headers["Location"])
                if hop == 5:
                    raise ValueError("Redirect limit exceeded")
                if not robots_request:
                    if url_policy is not None and not url_policy(target):
                        raise PermissionError("Redirect outside source publication scope")
                    self._allowed(target)
                # Do not forward conditional headers to another resource.
                url, headers = target, None
        raise ValueError("Redirect limit exceeded")

    @staticmethod
    def _read(response):
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Response exceeds collection limit")
        return raw.decode(response.headers.get_content_charset() or "utf-8", errors="replace")
    def _allowed(self, url):
        parts = urlsplit(url)
        host = parts.netloc
        if host not in self.robots:
            rp = RobotFileParser()
            try:
                with self._open("https://" + host + "/robots.txt", robots_request=True) as response:
                    rp.parse(self._read(response).splitlines())
            except HTTPError as exc:
                if exc.code not in (404, 410):
                    raise
                rp.parse(["User-agent: *", "Disallow:"])
            delay = rp.crawl_delay(USER_AGENT) or rp.crawl_delay("*") or 2
            rate = rp.request_rate(USER_AGENT) or rp.request_rate("*")
            if rate:
                delay = max(delay, rate.seconds / rate.requests)
            self.robots[host] = (rp, delay)
        if not self.robots[host][0].can_fetch(USER_AGENT, url):
            raise PermissionError("Blocked by robots.txt")
    def fetch(self, url, previous=None):
        self._allowed(url)
        previous = previous or {}
        headers = {"Accept": "text/html, application/xhtml+xml"}
        for key, header in [("etag", "If-None-Match"), ("last_modified", "If-Modified-Since")]:
            if previous.get(key):
                headers[header] = previous[key]
        try:
            with self._open(url, headers) as response:
                if response.headers.get_content_type() not in ("text/html", "application/xhtml+xml"):
                    raise ValueError("Unsupported content type")
                text = normalize_html(self._read(response))
                if len(text) < 80:
                    raise ValueError("Insufficient extracted content; check JS rendering or access")
                return FetchResult(text, response.headers.get("ETag"), response.headers.get("Last-Modified"))
        except HTTPError as exc:
            if exc.code == 304 and previous.get("hash"):
                return FetchResult(None, not_modified=True)
            raise
