"""Audit-v3 regression tests (Lane D).

Covers the v3 surface added by Lanes A/B/C:
- POST /api/outreach/sequences (flat create, was 405) and
  GET /api/tasks/{id}/logs;
- emailfinder blank-name handling (no ".@domain" candidates, role mode)
  and the 5s SMTP verification budget;
- app.search.tool_selector deterministic engine picks + catalog;
- app.search.parallel_hunt with ALL engines faked (per-source statuses,
  dedupe, honest-zero message) — no live network anywhere;
- onboarding persistence (skipped / completed) + Smart Q&A shape and
  Q3 pre-selection matching tool_selector;
- inbox SalesGPT stage labels (STAGE_BY_CATEGORY);
- tools catalog counts (26 integrated / 3 installable / 33 reference);
- frontend/app.js source contracts (sqNormOpt, wizard, pollResearch,
  sequence builder).

All network is stubbed/faked: hunt engines are monkeypatched, SMTP is
monkeypatched, and hunt candidates carry email+description so the
enrich/email pipeline steps skip them entirely.
"""
from __future__ import annotations

import inspect
import json
import time
import uuid
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _make_project(client, headers, **kw) -> dict:
    body = {"name": f"V3 {uuid.uuid4().hex[:8]}"}
    body.update(kw)
    resp = client.post("/api/projects", json=body, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _make_segment(client, headers, project_id, **kw) -> dict:
    body = {"name": f"V3 seg {uuid.uuid4().hex[:6]}", "keywords": ["saas"]}
    body.update(kw)
    resp = client.post(f"/api/projects/{project_id}/segments",
                       json=body, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


# ------------------------------------------------------- sequences + tasks
def test_create_sequence_flat_route(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    seg = _make_segment(client, headers, project["id"])
    resp = client.post("/api/outreach/sequences", headers=headers, json={
        "segment_id": seg["id"], "name": "V3 cold intro", "status": "draft",
        "steps": [{"delay_days": 0, "subject": "Quick idea for {{company}}",
                   "body_template": "Hi {{name}}, ..."},
                  {"delay_days": 3, "subject": "Following up",
                   "body_template": "Bumping this."}],
    })
    assert resp.status_code == 200, resp.text
    seq = resp.json()
    assert seq["name"] == "V3 cold intro"
    assert seq["segment_id"] == seg["id"]
    assert len(seq.get("steps") or []) == 2
    listed = client.get("/api/outreach/sequences",
                        params={"segment_id": seg["id"]}, headers=headers)
    assert listed.status_code == 200
    assert any(s["id"] == seq["id"] for s in listed.json()["sequences"])


def test_create_sequence_missing_segment_404(auth_client):
    client, headers, _ = auth_client
    resp = client.post("/api/outreach/sequences", headers=headers, json={
        "segment_id": 99999999, "name": "nope", "steps": []})
    assert resp.status_code == 404


def test_task_logs_endpoint(auth_client):
    client, headers, _ = auth_client
    from app.agents import tasks as task_store
    tid = task_store.create_task("tester", "manual", "V3 logs task", {})
    task_store.log_task(tid, "info", "hello v3")
    task_store.log_task(tid, "info", "PROGRESS {\"engine\": \"web\"}")
    resp = client.get(f"/api/tasks/{tid}/logs", headers=headers)
    assert resp.status_code == 200, resp.text
    logs = resp.json()["logs"]
    assert isinstance(logs, list) and len(logs) >= 2
    assert any("hello v3" in (row.get("message") or "") for row in logs)


def test_task_logs_missing_task_404(auth_client):
    client, headers, _ = auth_client
    resp = client.get("/api/tasks/99999999/logs", headers=headers)
    assert resp.status_code == 404


# ------------------------------------------------------------- emailfinder
def test_generate_candidates_blank_names_no_dot_at():
    from app.search import emailfinder
    cands = emailfinder.generate_candidates("", "", "example.com")
    assert all(".@" not in c["email"] for c in cands)
    assert all(not c["email"].startswith((".", "_")) for c in cands)
    # One-sided blanks must not produce malformed locals either.
    for first, last in (("john", ""), ("", "doe"), (" ", " ")):
        for c in emailfinder.generate_candidates(first, last, "example.com"):
            assert ".@" not in c["email"]


def test_find_email_blank_names_routes_to_role_mode(monkeypatch):
    from app.search import emailfinder
    monkeypatch.setattr(emailfinder, "verify_email_smtp",
                        lambda email, budget_seconds=5.0: {
                            "email": email, "status": "unknown", "mx": [],
                            "catch_all": None, "note": "stubbed"})
    result = emailfinder.find_email("", "", "example.com", verify=True)
    assert result["mode"] == "role"
    assert result["email"].split("@")[0] in emailfinder.ROLE_LOCALS


def test_role_email_locals_are_the_four_roles():
    from app.search import emailfinder
    assert emailfinder.ROLE_LOCALS == ["contact", "hello", "info", "support"]
    out = emailfinder.find_role_emails("example.com", verify=False)
    assert out["mode"] == "role"
    assert {c["email"] for c in out["candidates"]} == {
        f"{local}@example.com" for local in emailfinder.ROLE_LOCALS}


def test_smtp_budget_default_is_five_seconds():
    from app.search import emailfinder
    sig = inspect.signature(emailfinder.verify_email_smtp)
    assert sig.parameters["budget_seconds"].default == 5.0


def test_smtp_budget_cap_returns_unknown_with_timeout_note(monkeypatch):
    from app.search import emailfinder

    monkeypatch.setattr(emailfinder, "lookup_mx",
                        lambda domain: ["mx.example.com"])

    def slow_probe(mx_host, email, timeout=6.0):
        time.sleep(0.7)  # burn past the (clamped 0.5s) budget
        return 250

    monkeypatch.setattr(emailfinder, "_smtp_rcpt", slow_probe)
    started = time.monotonic()
    out = emailfinder.verify_email_smtp("a@example.com", budget_seconds=0.5)
    elapsed = time.monotonic() - started
    assert out["status"] == "unknown"
    assert "timed out" in out["note"]
    assert elapsed < 3.0  # test stays fast; no second probe after budget


# ------------------------------------------------------------ tool_selector
def test_engine_catalog_has_exactly_six_ids():
    from app.search.tool_selector import engine_catalog
    ids = [e["id"] for e in engine_catalog()]
    assert ids == ["jobspy", "maps", "osint", "web", "linkedin", "community"]


def _pick_ids(project, segment=None):
    from app.search.tool_selector import select_engines
    return [p["id"] for p in select_engines(project, segment)]


def test_selector_saas_profile():
    ids = _pick_ids({"description": "A SaaS software platform for creators",
                     "services": "AI video app"})
    for expected in ("jobspy", "community", "linkedin", "osint"):
        assert expected in ids


def test_selector_local_profile_maps_first():
    ids = _pick_ids({}, {"name": "Clinics", "keywords": ["dentist clinic"],
                         "target_geo": "Lahore"})
    assert ids[0] == "maps"


def test_selector_enterprise_large_size():
    ids = _pick_ids({}, {"name": "Big accounts",
                         "target_company_size": "1000+"})
    assert "linkedin" in ids and "jobspy" in ids
    assert ids[0] == "linkedin"


def test_selector_ecommerce():
    ids = _pick_ids({"description": "Shopify store brand, D2C retail"})
    assert "community" in ids and "maps" in ids


def test_selector_empty_profile_default():
    ids = _pick_ids({}, None)
    assert 3 <= len(ids) <= 4
    assert ids[0] == "web"


# ------------------------------------------------------------ parallel_hunt
def _hunt_segment(client, headers):
    project = _make_project(client, headers)
    return _make_segment(client, headers, project["id"],
                         target_lead_count=50)


def _fake_cand(name, domain, source):
    return {"kind": "company", "name": name, "company_name": name,
            "domain": domain, "website": f"https://{domain}",
            "email": f"hello@{domain}", "phone": "", "title": "",
            "location": "", "linkedin_url": "", "source": source,
            "description": "Fake candidate (email+description set so the "
                           "enrich/email steps skip it — no network).",
            "raw": {}}


def test_parallel_hunt_statuses_and_dedupe(auth_client, monkeypatch):
    client, headers, _ = auth_client
    seg = _hunt_segment(client, headers)
    from app.search import parallel_hunt as ph

    dom = f"dup-{uuid.uuid4().hex[:8]}.example.com"
    fakes = {
        "web": lambda s, c: [_fake_cand("Dup Co", dom, "web")],
        "osint": lambda s, c: [_fake_cand("Dup Co Again", dom, "osint")],
        "jobspy": lambda s, c: (_ for _ in ()).throw(RuntimeError("boom")),
        "maps": lambda s, c: [],
    }
    monkeypatch.setattr(ph, "ENGINE_FUNCS", fakes)
    result = ph.run_hunt(seg["id"],
                         engines=["web", "osint", "jobspy", "maps"])
    by_engine = {s["engine"]: s["status"] for s in result["sources"]}
    assert by_engine == {"web": "done", "osint": "done",
                         "jobspy": "error", "maps": "empty"}
    assert result["found"] == 2
    assert result["inserted"] == 1  # same domain twice -> inserted once


def test_parallel_hunt_honest_zero(auth_client, monkeypatch):
    client, headers, _ = auth_client
    seg = _hunt_segment(client, headers)
    from app.search import parallel_hunt as ph
    monkeypatch.setattr(ph, "ENGINE_FUNCS",
                        {"web": lambda s, c: [], "osint": lambda s, c: []})
    result = ph.run_hunt(seg["id"], engines=["web", "osint"])
    assert result["inserted"] == 0
    assert result["found"] == 0
    msg = result["message"]
    assert "No new leads found" in msg
    assert "web" in msg and "osint" in msg  # sources are named
    assert "free search API key" in msg  # suggests adding a free search key


# --------------------------------------------------------------- onboarding
def test_onboarding_skipped_persists_and_smart_qa_reflects(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    resp = client.post(f"/api/projects/{project['id']}/onboarding",
                       headers=headers,
                       json={"status": "skipped", "answers": {}})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "skipped"
    got = client.get(f"/api/projects/{project['id']}/onboarding",
                     headers=headers)
    assert got.json()["status"] == "skipped"
    qa = client.get(f"/api/projects/{project['id']}/smart-qa",
                    headers=headers)
    assert qa.status_code == 200
    assert qa.json()["onboarding"]["status"] == "skipped"


def test_onboarding_completed_answers_persist(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    answers = {"target": "SaaS founders", "goal_type": "call",
               "link": "https://example.com/book",
               "engines": ["web", "osint"]}
    resp = client.post(f"/api/projects/{project['id']}/onboarding",
                       headers=headers,
                       json={"status": "completed", "answers": answers})
    assert resp.status_code == 200, resp.text
    assert resp.json()["answers"] == answers
    # NOTE: set_onboarding only persists status+answers on the project row
    # (no goal/segment side effects in app/gtm/onboarding.py) — assert the
    # stored state round-trips through both read routes.
    got = client.get(f"/api/projects/{project['id']}/onboarding",
                     headers=headers)
    assert got.json() == {"status": "completed", "answers": answers}
    qa = client.get(f"/api/projects/{project['id']}/smart-qa",
                    headers=headers)
    assert qa.json()["onboarding"] == {"status": "completed",
                                       "answers": answers}


def test_onboarding_invalid_status_422(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    resp = client.post(f"/api/projects/{project['id']}/onboarding",
                       headers=headers,
                       json={"status": "bogus", "answers": {}})
    assert resp.status_code == 422


def test_smart_qa_shape_and_q3_preselection(auth_client):
    client, headers, _ = auth_client
    project = _make_project(
        client, headers,
        description="A SaaS software platform for video creators",
        services="AI video app")
    resp = client.get(f"/api/projects/{project['id']}/smart-qa",
                      headers=headers)
    assert resp.status_code == 200, resp.text
    qa = resp.json()
    questions = qa["questions"]
    assert len(questions) == 3
    assert [q["id"] for q in questions] == ["target", "goal", "engines"]
    # Q1 options are plain strings; Q2 options are {value,label} dicts —
    # the exact mixed shape the frontend sqNormOpt() fix normalises.
    assert all(isinstance(o, str) for o in questions[0]["options"] or ["x"])
    assert all(isinstance(o, dict) for o in questions[1]["options"])
    # Q3 pre-selected engines match tool_selector for this SaaS profile.
    from app.gtm import projects as projects_mod
    from app.search.tool_selector import select_engines
    stored = projects_mod.get_project(project["id"])
    expected = {p["id"] for p in select_engines(stored, None)}
    selected = {o["value"] for o in questions[2]["options"] if o["selected"]}
    assert selected == expected
    assert {"jobspy", "community", "linkedin", "osint"} <= selected


# ------------------------------------------------------------ inbox stages
def test_stage_by_category_has_eight_salesgpt_labels():
    from app.gtm.inbox_gtm import STAGE_BY_CATEGORY
    assert len(STAGE_BY_CATEGORY) == 8
    assert set(STAGE_BY_CATEGORY) == {
        "interested", "meeting_booked", "objection", "not_interested",
        "unsubscribe", "out_of_office", "referral", "other"}


def test_classify_message_stage_label_matches_mapping():
    from app.db import get_conn
    from app.gtm import inbox_gtm
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO email_messages (subject, from_addr, body_text, "
            "created_at) VALUES (?, ?, ?, ?)",
            ("Re: intro", "lead@example.com",
             "Sounds great, tell me more!", "2026-11-28T00:00:00Z"))
        conn.commit()
        mid = int(cur.lastrowid)
    # Default provider in tests is the deterministic mock, whose classify
    # branch returns category "interested".
    out = inbox_gtm.classify_message(mid)
    assert out is not None
    assert out["ai_category"] in inbox_gtm.STAGE_BY_CATEGORY
    assert out["stage_label"] == \
        inbox_gtm.STAGE_BY_CATEGORY[out["ai_category"]]
    assert out["stage_label"] in set(inbox_gtm.STAGE_BY_CATEGORY.values())
    rows = inbox_gtm.list_classified()
    row = next(r for r in rows if r["id"] == mid)
    assert row["stage_label"] == out["stage_label"]


# -------------------------------------------------------------- tools data
def test_tools_catalog_counts():
    data = json.loads((REPO / "app" / "tools_catalog" / "data.json")
                      .read_text(encoding="utf-8"))
    items = data["tools"] if isinstance(data, dict) else data
    assert len(items) == 62
    counts = {}
    for item in items:
        counts[item["integration_status"]] = \
            counts.get(item["integration_status"], 0) + 1
    assert counts == {"integrated": 26, "installable": 3, "reference": 33}
    by_id = {item["id"]: item for item in items}
    assert by_id["jobspy"]["integration_status"] == "integrated"
    assert by_id["jina-reader"]["integration_status"] == "integrated"


# -------------------------------------------------------- frontend sources
@pytest.fixture(scope="module")
def app_js() -> str:
    return (REPO / "frontend" / "app.js").read_text(encoding="utf-8")


def test_frontend_sqnormopt_defined_and_used(app_js):
    assert "function sqNormOpt(o)" in app_js
    # Used in Smart Q&A rendering AND the onboarding wizard rendering.
    assert app_js.count("sqNormOpt") >= 5
    assert ".map(sqNormOpt)" in app_js


def test_frontend_wizard_step_indicator_and_skip(app_js):
    assert "'Question ' + (state.step + 1) + ' of ' + questions.length" in app_js
    assert "Skip for now" in app_js
    assert "maybeOpenOnboarding" in app_js


def test_frontend_pollresearch_45_attempts(app_js):
    start = app_js.index("async function pollResearch")
    snippet = app_js[start:start + 400]
    assert "i < 45" in snippet
    assert "3000" in snippet  # 3s between attempts, updated in place


def test_frontend_sequence_builder_structure(app_js):
    # Reality from Lane C (grep-verified): step rows are .seq-step-row divs
    # inside #seq-steps-rows, with .seq-delay/.seq-subject/.seq-body inputs;
    # there are no data-* attributes on the step rows themselves.
    assert "seq-step-row" in app_js
    assert "seq-steps-rows" in app_js
    for cls in ("seq-delay", "seq-subject", "seq-body"):
        assert cls in app_js
    assert "seq-gen-ai" in app_js
    assert "Generate Sequence with AI" in app_js
    assert "apiPost('/api/outreach/sequences'" in app_js
