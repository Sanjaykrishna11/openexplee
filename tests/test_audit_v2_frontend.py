"""Audit-v2 frontend regressions (Lane C) — grep/served-markup assertions
over the static frontend, following the test_themes.py / test_connect.py
pattern. Each test pins one audit fix so it cannot silently regress:

- V2-P0-1  goal selector sends canonical backend GOAL_TYPES only.
- V2-P0-4  chat uses the canonical /api/chat/sessions routes.
- V2-P1-5  provider grid CSS overflow guards + Connect page cache-only visit.
- V2-P1-6  Doctor renders head + skeleton cards before awaiting diagnostics.
- V2-P1-7  project page truthfulness (stepper, goal state, step restore,
           URL dedupe/clear, manual description, URL wrapping).
- V2-P1-8  delete-project wiring (modal button, confirm, DELETE call).
- V2-P2-9  boot order (status before /me, /me gated), modal scroll/required
           marks, sidebar internal scroll, dashboard funnel de-duplication.
"""
from __future__ import annotations

import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


def _read(name: str) -> str:
    return (FRONTEND / name).read_text(encoding="utf-8")


def _appjs() -> str:
    return _read("app.js")


def _boot_fn() -> str:
    """The bootApp function body, sliced out of app.js."""
    js = _appjs()
    start = js.index("async function bootApp()")
    end = js.index("/* ---------- Dashboard", start)
    return js[start:end]


# ------------------------------------------------------------- V2-P0-1 goals
def test_goal_selector_uses_canonical_backend_values():
    js = _appjs()
    for value in ("call", "writing", "signup", "meeting", "link"):
        assert re.search(r"\{ v: '" + value + r"', label:", js), value
    # Labels stay human-friendly.
    for label in ("Book a call", "Get replies", "Get signups"):
        assert label in js


def test_goal_alias_values_absent_from_frontend():
    for name in ("app.js", "js/api.js", "js/ui.js", "js/theme.js"):
        text = _read(name)
        for alias in ("book_call", "get_replies", "get_signups"):
            assert alias not in text, f"{alias} leaked into {name}"


def test_goal_default_selected_type_is_canonical():
    js = _appjs()
    assert "goal ? goal.goal_type : 'call'" in js


# -------------------------------------------------------------- V2-P0-4 chat
def test_chat_uses_canonical_sessions_routes():
    js = _appjs()
    assert "apiGet('/api/chat/sessions' + projectQs())" in js
    assert "'/api/chat/sessions/' + chatState.sessionId + '/messages'" in js
    assert "apiPost('/api/chat/sessions', {" in js
    assert "{ content: text }" in js


def test_agents_chat_routes_absent_everywhere():
    for path in FRONTEND.rglob("*"):
        if path.is_file() and path.suffix in (".js", ".html"):
            assert "agents/chat" not in path.read_text(encoding="utf-8"), path.name


# ------------------------------------------------- V2-P1-5 grid + connect page
def test_grid_css_overflow_guards():
    css = _read("styles.css")
    assert "grid-template-columns:repeat(3,minmax(0,1fr))" in css
    assert ".grid>*{min-width:0}" in css
    assert ".prov-card{display:flex;flex-direction:column;gap:10px;min-width:0}" in css
    assert "overflow-wrap:anywhere" in css


def test_connect_page_visit_does_not_refresh():
    js = _appjs()
    models = js[js.index("ROUTES.models = async function"):]
    models = models[: models.index("/* ---------- Doctor")]
    # The refresh POST exists exactly once, inside the forceRefresh branch.
    assert models.count("apiPost('/api/connect/refresh'") == 1
    branch = models.index("if (connectState.forceRefresh)")
    refresh = models.index("apiPost('/api/connect/refresh'")
    cached = models.index("apiGet('/api/connect/providers')")
    assert branch < refresh < cached
    # A subtle checking indicator renders with the skeleton, not a blocker.
    assert 'id="prov-checking"' in models and "checking…" in models


# ------------------------------------------------------------ V2-P1-6 doctor
def test_doctor_skeleton_renders_before_diagnostics_await():
    js = _appjs()
    doctor = js[js.index("ROUTES.doctor = async function"):]
    doctor = doctor[: doctor.index("/* ---------- Deployment")]
    head = doctor.index("pageHead('System Health'")
    skel = doctor.index("skeletonCards(4)")
    await_diag = doctor.index("await apiGet('/api/diagnostics')")
    assert head < skel < await_diag


# ------------------------------------------------------- V2-P1-7 project page
def test_step1_done_requires_research_done_and_pages_indexed():
    js = _appjs()
    assert "1: researchStatus === 'done' && pagesIndexed > 0" in js
    assert "'In progress'" in js  # running research is never shown as Done


def test_unsaved_goal_never_claims_goal_set():
    js = _appjs()
    # Empty goal payloads are normalised back to null before rendering.
    assert "if (goal && !goal.goal_type && !goal.id && !goal.link" in js
    assert "'Goal not set yet'" in js


def test_active_step_persists_across_rerender():
    js = _appjs()
    assert "'oe_project_step_' + id" in js
    assert "localStorage.getItem(stepStorageKey)" in js
    assert "localStorage.setItem(stepStorageKey, String(n))" in js


def test_knowledge_add_clears_input_and_sites_deduped():
    js = _appjs()
    assert "if (urlInput) urlInput.value = '';" in js
    assert "normSiteUrl" in js and "seenSiteKeys" in js


def test_manual_description_fallback_present():
    js = _appjs()
    assert 'id="manual-desc-form"' in js
    assert "Add a short description manually" in js
    # Saves through the existing project update flow (PUT via apiSave).
    assert "await apiSave('/api/projects/' + encodeURIComponent(id), body);" in js


def test_long_url_wrapping_class_wired():
    js = _appjs()
    css = _read("styles.css")
    assert "url-wrap" in js
    assert ".url-wrap{overflow-wrap:anywhere" in css


# ------------------------------------------------------ V2-P1-8 delete project
def test_delete_project_wiring_present():
    js = _appjs()
    assert 'id="pf-delete"' in js                      # Edit-modal button
    assert 'id="proj-delete"' in js                    # project page button
    assert "async function deleteProjectFlow(project)" in js
    flow = js[js.index("async function deleteProjectFlow"):]
    flow = flow[: flow.index("/* Project create/edit")]
    assert "confirmModal('Delete this project?'" in flow
    assert "apiDel('/api/projects/' + encodeURIComponent(project.id))" in flow
    assert "OE.setProject(null)" in flow               # clears current project
    assert "location.hash = '#/projects';" in flow


# -------------------------------------------------------------- V2-P2-9 boot
def test_boot_reads_status_before_me_and_gates_me():
    boot = _boot_fn()
    status = boot.index("'/api/auth/status'")
    me = boot.index("'/api/auth/me'")
    assert status < me
    # /me is conditional: it sits inside the sessionPossible branch, which is
    # derived from the status payload + the persisted login hint.
    gate = boot.index("if (sessionPossible)")
    assert status < gate < me
    assert "st.registration_open" in boot
    assert "hasSessionHint()" in boot


def test_session_hint_set_on_login_and_cleared_on_logout():
    js = _appjs()
    assert "if (OE.user) setSessionHint(true);" in js
    wire = js[js.index("function wireShell()"):]
    assert "setSessionHint(false)" in wire


def test_project_modal_scrollable_with_required_marks():
    js = _appjs()
    css = _read("styles.css")
    assert 'class="modal-scroll"' in js
    assert "modal-actions" in js
    assert ".modal-scroll{overflow-y:auto" in css
    assert ".modal{ background" in css or "max-height:calc(100vh - 96px)" in css
    # Name is the one backend-required field; the rest are marked optional.
    assert "'Name *'" in js and 'id="pf-name" type="text" required' in js
    assert "Website URL (optional)" in js


def test_sidebar_nav_scrolls_internally():
    css = _read("styles.css")
    nav = re.search(r"\.sidebar nav\{[^}]*\}", css)
    assert nav and "min-height:0" in nav.group(0) and "overflow-y:auto" in nav.group(0)


def test_dashboard_funnel_has_bars_only_analytics_keeps_table():
    js = _appjs()
    dash = js[js.index("ROUTES.dashboard = async function"):]
    dash = dash[: dash.index("/* ---------- Chat")]
    assert 'aria-label="Funnel data"' not in dash     # duplicate table removed
    assert "funnel-bar" in dash                        # bars stay
    analytics = js[js.index("ROUTES.analytics = async function"):]
    analytics = analytics[: analytics.index("/* ---------- Outreach")]
    assert 'aria-label="Analytics data"' in analytics  # full table stays here


# ------------------------------------------------------------- served markup
def test_app_js_served_with_fixes(client):
    resp = client.get("/app.js")
    assert resp.status_code == 200
    assert "/api/chat/sessions" in resp.text
    assert "agents/chat" not in resp.text
    assert "book_call" not in resp.text
