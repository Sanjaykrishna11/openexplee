"""Same-domain BFS crawler with SSRF guard and robots.txt respect.

crawl_site(start_url, max_pages=25, max_depth=2, rate_delay=0.3)
    -> list of {"url", "title", "text"}

SSRF guard: the host is resolved and every resulting IP is checked; private,
loopback, link-local, multicast and reserved addresses are blocked, as are
non-http(s) schemes. Localhost / private targets are allowed ONLY when the
env var OPENEXPLEE_ALLOW_LOCAL_CRAWL=1 is set (needed for local test sites).
"""
from __future__ import annotations

import ipaddress
import os
import socket
import time
import urllib.robotparser
from collections import deque
from urllib.parse import urldefrag, urljoin, urlparse, urlunparse

import httpx

USER_AGENT = "OpenExpleeBot/1.0"
MAX_BYTES = 2 * 1024 * 1024  # skip pages larger than 2 MB
MAX_REDIRECT_HOPS = 5
_REDIRECT_STATUSES = (301, 302, 303, 307, 308)


class BlockedRedirectError(Exception):
    """A redirect hop pointed at a URL the SSRF guard forbids."""


class TooManyRedirectsError(Exception):
    """The redirect chain exceeded MAX_REDIRECT_HOPS."""


def allow_local_crawl() -> bool:
    return os.environ.get("OPENEXPLEE_ALLOW_LOCAL_CRAWL", "").strip() == "1"


def normalize_url(url: str) -> str:
    """Strip fragment, normalise scheme/host case, drop a trailing slash
    (except for the root path) so the same page dedupes to one entry."""
    url, _frag = urldefrag(url)
    parts = urlparse(url)
    scheme = (parts.scheme or "http").lower()
    netloc = parts.netloc.lower()
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return urlunparse((scheme, netloc, path, "", parts.query, ""))


def _ip_is_blocked(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def check_url_allowed(url: str) -> tuple[bool, str]:
    """Return (allowed, reason). Blocks bad schemes and, unless local crawl
    is explicitly enabled, hosts resolving to non-public IPs."""
    parts = urlparse(url)
    if parts.scheme not in ("http", "https"):
        return False, f"scheme not allowed: {parts.scheme!r}"
    host = parts.hostname
    if not host:
        return False, "missing host"
    if allow_local_crawl():
        # Local test mode: loopback/private hosts are allowed, but link-local
        # (incl. the cloud metadata IP 169.254.169.254), multicast and
        # unspecified addresses stay blocked in EVERY mode.
        try:
            infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        except OSError as exc:
            return False, f"DNS resolution failed for {host}: {exc}"
        for info in infos:
            ip_str = info[4][0]
            try:
                ip = ipaddress.ip_address(ip_str)
            except ValueError:
                return False, f"unparseable IP for {host}: {ip_str}"
            if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
                return False, f"host {host} resolves to always-blocked IP {ip_str}"
        return True, "ok (local crawl allowed)"
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except OSError as exc:
        return False, f"DNS resolution failed for {host}: {exc}"
    for info in infos:
        ip_str = info[4][0]
        if _ip_is_blocked(ip_str):
            return False, f"host {host} resolves to blocked IP {ip_str}"
    return True, "ok"


def is_url_allowed(url: str) -> bool:
    return check_url_allowed(url)[0]


def _load_robots(client: httpx.Client, start_url: str) -> tuple[urllib.robotparser.RobotFileParser | None, str]:
    """Fetch and parse robots.txt. On failure return (None, note) — the crawl
    proceeds but the caller can see robots could not be verified."""
    parts = urlparse(start_url)
    robots_url = urlunparse((parts.scheme, parts.netloc, "/robots.txt", "", "", ""))
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    try:
        resp = _fetch_following_redirects(client, robots_url)
        if resp.status_code >= 400:
            return None, f"robots.txt returned HTTP {resp.status_code}; proceeding without it"
        rp.parse(resp.text.splitlines())
        return rp, "robots.txt loaded"
    except Exception as exc:  # noqa: BLE001 - robots failure must not kill the crawl
        return None, f"robots.txt fetch failed ({exc}); proceeding without it"


def _fetch_following_redirects(client: httpx.Client, url: str) -> httpx.Response:
    """GET *url*, following redirects MANUALLY (the client is created with
    follow_redirects=False). Every redirect target is passed through
    check_url_allowed() BEFORE it is requested, so a 3xx can never bounce
    the crawler to a private/loopback/link-local/metadata address that the
    initial-URL check would have rejected. Raises BlockedRedirectError /
    TooManyRedirectsError; other httpx errors propagate to the caller."""
    current = url
    for _hop in range(MAX_REDIRECT_HOPS + 1):
        resp = client.get(current)
        if resp.status_code not in _REDIRECT_STATUSES:
            return resp
        location = resp.headers.get("location")
        if not location:
            return resp
        nxt = normalize_url(urljoin(current, location))
        allowed, reason = check_url_allowed(nxt)
        if not allowed:
            raise BlockedRedirectError(
                f"redirect from {current} to blocked URL {nxt}: {reason}")
        current = nxt
    raise TooManyRedirectsError(
        f"more than {MAX_REDIRECT_HOPS} redirects starting at {url}")


def fetch_url_text(url: str, timeout: float = 8.0) -> str:
    """Best-effort plain text for one URL. Tries the normal SSRF-guarded
    fetch first; when the extracted text is thin (< 200 chars — typical of
    JS-rendered pages) it retries through the keyless Jina Reader
    (https://r.jina.ai/<url>) and returns that markdown text. Never raises."""
    from .extract import extract_page

    text = ""
    try:
        allowed, _reason = check_url_allowed(url)
        if allowed:
            headers = {"User-Agent": USER_AGENT,
                       "Accept": "text/html,application/xhtml+xml"}
            with httpx.Client(headers=headers, timeout=timeout,
                              follow_redirects=False, trust_env=False) as client:
                resp = _fetch_following_redirects(client, url)
            if resp.status_code < 400 and len(resp.content) <= MAX_BYTES:
                text = extract_page(resp.text, url)["text"]
    except Exception:  # noqa: BLE001 - a failed direct fetch falls through to Jina
        text = text or ""
    if len(text.strip()) >= 200:
        return text
    try:
        resp = httpx.get(f"https://r.jina.ai/{url}",
                         headers={"User-Agent": USER_AGENT},
                         timeout=10.0, trust_env=False)
        if resp.status_code < 400 and resp.text and len(resp.text.strip()) > len(text.strip()):
            return resp.text
    except Exception:  # noqa: BLE001 - Jina is a fallback, never fatal
        pass
    return text


def crawl_site(start_url: str, max_pages: int = 25, max_depth: int = 2,
               rate_delay: float = 0.3,
               errors: list[dict] | None = None) -> list[dict]:
    """Breadth-first crawl of one domain. Returns [{url, title, text}].

    If *errors* (a list) is supplied, per-URL failures worth surfacing —
    notably redirects blocked by the SSRF guard — are appended to it as
    {"url", "error"} dicts instead of being silently skipped."""
    # Local import to avoid a hard import cycle at module load.
    from .extract import extract_page

    start_url = normalize_url(start_url)
    allowed, reason = check_url_allowed(start_url)
    if not allowed:
        raise ValueError(f"URL blocked by SSRF guard: {reason}")

    start_host = urlparse(start_url).netloc.lower()
    results: list[dict] = []
    seen: set[str] = {start_url}
    queue: deque[tuple[str, int]] = deque([(start_url, 0)])
    last_fetch_at: dict[str, float] = {}

    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}
    with httpx.Client(headers=headers, timeout=15.0, follow_redirects=False, trust_env=False) as client:
        robots, _robots_note = _load_robots(client, start_url)

        while queue and len(results) < max_pages:
            url, depth = queue.popleft()
            if robots is not None and not robots.can_fetch(USER_AGENT, url):
                continue
            host = urlparse(url).netloc.lower()
            waited = time.time() - last_fetch_at.get(host, 0.0)
            if last_fetch_at and waited < rate_delay:
                time.sleep(rate_delay - waited)
            try:
                resp = _fetch_following_redirects(client, url)
            except (BlockedRedirectError, TooManyRedirectsError) as exc:
                # SSRF-relevant failure: record it so callers can surface it.
                last_fetch_at[host] = time.time()
                if errors is not None:
                    errors.append({"url": url, "error": str(exc)})
                continue
            except Exception:  # noqa: BLE001 - one bad page must not kill the crawl
                last_fetch_at[host] = time.time()
                continue
            last_fetch_at[host] = time.time()
            if resp.status_code >= 400:
                continue
            ctype = resp.headers.get("content-type", "").lower()
            if "text/html" not in ctype and "application/xhtml" not in ctype:
                continue
            if len(resp.content) > MAX_BYTES:
                continue
            final_url = normalize_url(str(resp.url))
            page = extract_page(resp.text, final_url)
            results.append({"url": final_url, "title": page["title"], "text": page["text"]})
            seen.add(final_url)
            if depth >= max_depth:
                continue
            # Collect same-domain links for the next BFS level.
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(resp.text, "html.parser")
                for a in soup.find_all("a", href=True):
                    nxt = normalize_url(urljoin(final_url, a["href"]))
                    nparts = urlparse(nxt)
                    if nparts.scheme not in ("http", "https"):
                        continue
                    if nparts.netloc.lower() != start_host:
                        continue
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append((nxt, depth + 1))
            except Exception:  # noqa: BLE001
                continue
    return results
