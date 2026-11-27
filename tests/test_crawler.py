"""Crawler vs a local fixture site: indexing, robots.txt, SSRF guard."""
from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path

import pytest

SITE_DIR = Path(__file__).parent / "fixtures" / "site"


@pytest.fixture(scope="module")
def fixture_site_url():
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(SITE_DIR)
    )
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()


def test_crawl_indexes_pages_and_respects_robots(fixture_site_url):
    from app.crawl.crawler import crawl_site

    pages = crawl_site(fixture_site_url + "/index.html", max_pages=10, rate_delay=0)
    urls = [p["url"] for p in pages]
    assert any(u.endswith("/index.html") or u.rstrip("/").endswith(str(
        fixture_site_url.rsplit(":", 1)[-1])) for u in urls), urls
    assert any("page2.html" in u for u in urls), urls
    # robots.txt disallows /secret.html — it must not be crawled.
    assert not any("secret.html" in u for u in urls), urls
    assert all(p["text"].strip() for p in pages)


# ------------------------------------------------------- dynamic test server
class _DynHandler(http.server.BaseHTTPRequestHandler):
    """Serves class-level `routes`: path -> (status, headers, body)."""
    routes: dict = {}

    def do_GET(self):  # noqa: N802 - BaseHTTPRequestHandler API
        entry = type(self).routes.get(self.path)
        if entry is None:
            self.send_response(404)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><body>not found</body></html>")
            return
        status, headers, body = entry
        self.send_response(status)
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        if body:
            self.wfile.write(body.encode("utf-8") if isinstance(body, str) else body)

    def log_message(self, *args):  # keep test output clean
        pass


@pytest.fixture()
def dyn_site():
    routes: dict = {}
    handler = type("DynHandler", (_DynHandler,), {"routes": routes})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", routes
    finally:
        server.shutdown()


_LONG_PAGE = (
    "<html><head><title>Real Page</title></head><body><h1>Real Page</h1>"
    "<p>This is the real destination page with plenty of genuine text so "
    "the crawler extracts a healthy amount of content from it for tests "
    "that need more than two hundred characters of body text overall.</p>"
    "<p>Second paragraph adds even more deterministic filler text here.</p>"
    "</body></html>"
)


def test_redirect_to_blocked_metadata_ip_is_blocked(dyn_site):
    """Flow-2 regression: a 302 to the cloud-metadata IP must be refused by
    check_url_allowed on the redirect hop — even with local crawl enabled
    for the fixture server (link-local stays blocked in every mode)."""
    base, routes = dyn_site
    routes["/redir-meta"] = (
        302, [("Location", "http://169.254.169.254/latest/meta-data/")], "")
    from app.crawl.crawler import check_url_allowed, crawl_site

    allowed, _reason = check_url_allowed("http://169.254.169.254/latest/meta-data/")
    assert allowed is False
    errors: list = []
    pages = crawl_site(base + "/redir-meta", rate_delay=0, errors=errors)
    assert pages == []
    assert errors and "blocked" in errors[0]["error"], errors


def test_redirect_to_allowed_target_is_followed(dyn_site):
    base, routes = dyn_site
    routes["/hop"] = (302, [("Location", "/real.html")], "")
    routes["/real.html"] = (200, [("Content-Type", "text/html")], _LONG_PAGE)
    from app.crawl.crawler import crawl_site

    pages = crawl_site(base + "/hop", rate_delay=0)
    assert len(pages) == 1
    assert pages[0]["url"].endswith("/real.html")
    assert "real destination page" in pages[0]["text"]


def test_website_create_is_async_and_task_completes(auth_client, fixture_site_url):
    """Flow-1: POST /api/websites returns immediately with a queued task;
    running the task (existing synchronous test pattern) indexes the site."""
    client, headers, _user = auth_client
    resp = client.post("/api/websites", headers=headers,
                       json={"url": fixture_site_url + "/index.html"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert isinstance(body["task_id"], int)
    assert body["website"]["status"] == "pending"  # not yet crawled

    from app.agents.runner import run_task_now
    task = run_task_now(body["task_id"])
    assert task["status"] == "done", task

    got = client.get(f"/api/websites/{body['website']['id']}", headers=headers)
    assert got.status_code == 200
    site = got.json()["website"]
    assert site["status"] == "indexed"
    assert site["pages_count"] >= 2
    assert "extraction_warning" in site


def test_reindex_replaces_stale_memories(auth_client, dyn_site):
    """Flow-4: re-indexing deletes the previous website-scope memories."""
    _client, _headers, user = auth_client
    base, routes = dyn_site
    routes["/mutable.html"] = (200, [("Content-Type", "text/html")],
        "<html><head><title>Mutable Co</title></head><body>"
        "<p>AlphaWidgets AlphaWidgets AlphaWidgets make deterministic "
        "alpha gadgets for alpha customers in alpha markets worldwide "
        "with alpha-grade quality and alpha support plans included.</p>"
        "</body></html>")
    from app.crawl import knowledge
    from app.db import get_conn

    site = knowledge.create_website(user["id"], base + "/mutable.html")
    result = knowledge.index_website(site["id"], user_id=user["id"])
    assert result["status"] == "indexed", result

    def _memory_contents():
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT content FROM memories WHERE scope = 'website' AND owner = ?",
                (str(site["id"]),)).fetchall()
        return [r["content"] for r in rows]

    assert any("AlphaWidgets" in c for c in _memory_contents())
    routes["/mutable.html"] = (200, [("Content-Type", "text/html")],
        "<html><head><title>Mutable Co</title></head><body>"
        "<p>BetaWidgets BetaWidgets BetaWidgets build completely different "
        "beta tooling for beta teams in beta regions with beta-grade "
        "reliability and beta onboarding packages included today.</p>"
        "</body></html>")
    result = knowledge.index_website(site["id"], user_id=user["id"])
    assert result["status"] == "indexed", result
    contents = _memory_contents()
    assert contents and all("AlphaWidgets" not in c for c in contents), contents
    assert any("BetaWidgets" in c for c in contents)


def test_cross_user_website_access_denied(auth_client, fixture_site_url):
    """Flow-5: another user gets 404 on GET and on reindex."""
    client, headers, _user = auth_client
    resp = client.post("/api/websites", headers=headers,
                       json={"url": fixture_site_url + "/index.html"})
    assert resp.status_code == 200, resp.text
    website_id = resp.json()["website"]["id"]

    from datetime import datetime, timezone
    from app.db import get_conn
    from app.security import create_session, hash_password
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, name, created_at) "
            "VALUES (?, ?, ?, ?)",
            ("other-user@example.com", hash_password("other-password-123"),
             "Other User", datetime.now(timezone.utc).isoformat()))
        other_id = cur.lastrowid
    other_headers = {"Authorization": f"Bearer {create_session(other_id)}"}

    # A separate client: the shared one carries user A's session cookie,
    # which the auth dependency prefers over the Bearer header.
    from fastapi.testclient import TestClient
    from app.main import app as _app
    with TestClient(_app) as client_b:
        assert client_b.get(f"/api/websites/{website_id}",
                            headers=other_headers).status_code == 404
        assert client_b.post(f"/api/websites/{website_id}/reindex",
                             headers=other_headers).status_code == 404
    # The owner can still read it.
    assert client.get(f"/api/websites/{website_id}",
                      headers=headers).status_code == 200


def test_low_text_site_gets_extraction_warning(auth_client, dyn_site):
    """Flow-3: a JS-shell-style page with almost no text is flagged."""
    client, headers, _user = auth_client
    base, routes = dyn_site
    routes["/thin.html"] = (200, [("Content-Type", "text/html")],
                            "<html><body><div id='root'>Loading…</div></body></html>")
    resp = client.post("/api/websites", headers=headers,
                       json={"url": base + "/thin.html"})
    assert resp.status_code == 200, resp.text
    body = resp.json()

    from app.agents.runner import run_task_now
    task = run_task_now(body["task_id"])
    assert task["status"] == "done", task
    assert task["result"]["extraction_warning"].startswith(
        "This site appears to use JavaScript rendering")
    assert task["result"]["profile"]["extraction_warning"] == \
        task["result"]["extraction_warning"]

    got = client.get(f"/api/websites/{body['website']['id']}", headers=headers)
    assert got.json()["website"]["extraction_warning"] == \
        task["result"]["extraction_warning"]


def test_project_from_website_is_async(auth_client, fixture_site_url):
    """Flow-1: POST /api/projects/from-website queues indexing; the task
    backfills the project's profile fields when it completes."""
    client, headers, _user = auth_client
    resp = client.post("/api/projects/from-website", headers=headers,
                       json={"url": fixture_site_url + "/index.html"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert isinstance(body["task_id"], int)
    project_id = body["project"]["id"]
    assert body["project"]["name"] == "127.0.0.1"  # domain placeholder

    from app.agents.runner import run_task_now
    task = run_task_now(body["task_id"])
    assert task["status"] == "done", task

    got = client.get(f"/api/projects/{project_id}", headers=headers)
    assert got.status_code == 200
    project = got.json()
    assert project["name"] != "127.0.0.1"  # backfilled from the profile
    assert project["description"]  # backfilled, non-empty


def test_crawl_ssrf_blocks_metadata_ip(monkeypatch):
    # conftest enables OPENEXPLEE_ALLOW_LOCAL_CRAWL=1 for the fixture site;
    # Lane 4's guard treats that flag as "allow everything", so disable it
    # here to verify the production SSRF behaviour. (Note for Lane 4: the
    # local-crawl hatch currently also unblocks link-local metadata IPs —
    # arguably 169.254.169.254 should stay blocked even in local mode.)
    monkeypatch.setenv("OPENEXPLEE_ALLOW_LOCAL_CRAWL", "")
    from app.crawl.crawler import check_url_allowed, crawl_site

    allowed, _reason = check_url_allowed("http://169.254.169.254/latest/meta-data/")
    assert allowed is False
    with pytest.raises(ValueError):
        crawl_site("http://169.254.169.254/", rate_delay=0)
