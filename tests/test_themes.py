"""Theme system tests — Geist + Editorial themes, switcher, persistence.

The frontend is a two-theme system over ONE shared DOM: styles.css holds
theme-agnostic components driven by semantic tokens; theme-geist.css and
theme-editorial.css define every token. These tests pin the contract:
both theme files complete, no old trust-blue hexes anywhere, the shell
wires the switcher, and the choice persists through the settings API.
"""
from __future__ import annotations

import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

REQUIRED_TOKENS = [
    "--bg", "--surface", "--surface-muted", "--surface-hover", "--surface-active",
    "--border", "--border-strong",
    "--text", "--text-body", "--text-muted", "--text-faint", "--text-link",
    "--color-primary", "--color-on-primary", "--color-primary-hover",
    "--color-primary-pressed", "--primary-soft", "--primary-border",
    "--accent", "--accent-strong", "--accent-soft",
    "--success", "--success-bg", "--success-border",
    "--warning", "--warning-bg", "--warning-border",
    "--danger", "--danger-bg", "--danger-border",
    "--neutral", "--neutral-bg",
    "--chart-1", "--chart-2", "--chart-3", "--chart-4", "--chart-5", "--chart-6",
    "--sidebar-bg", "--sidebar-border", "--sidebar-text", "--sidebar-muted",
    "--sidebar-hover", "--sidebar-active-bg", "--sidebar-active-text",
    "--sidebar-accent", "--sidebar-active-icon",
    "--nav-badge-bg", "--nav-badge-text",
    "--font-body", "--font-mono", "--font-display",
    "--radius-sm", "--radius-md", "--radius-lg",
    "--shadow-xs", "--shadow-md", "--shadow-lg", "--backdrop",
]

OLD_THEME_HEXES = [
    "#2563EB", "#1D4ED8", "#1E40AF", "#3B82F6", "#60A5FA", "#93C5FD",
    "#0F172A", "#EFF6FF", "#DBEAFE", "#BFDBFE",
]


def _read(name: str) -> str:
    return (FRONTEND / name).read_text(encoding="utf-8")


def test_theme_files_exist():
    assert (FRONTEND / "theme-geist.css").is_file()
    assert (FRONTEND / "theme-editorial.css").is_file()
    assert (FRONTEND / "js" / "theme.js").is_file()


def test_both_themes_define_all_tokens():
    for name in ("theme-geist.css", "theme-editorial.css"):
        css = _read(name)
        missing = [t for t in REQUIRED_TOKENS if not re.search(re.escape(t) + r"\s*:", css)]
        assert not missing, f"{name} is missing tokens: {missing}"


def test_geist_tokens_match_reference():
    css = _read("theme-geist.css")
    for snippet in ("--bg: #FAFAFA", "--accent: #0B8F7A", "--accent-strong: #087765",
                    "--text: #18181B", "--border: #E7E7EA", "Geist"):
        assert snippet in css, f"geist theme lost reference value {snippet!r}"


def test_geist_dark_variant_present():
    css = _read("theme-geist.css")
    assert "prefers-color-scheme: dark" in css
    dark = css.split("prefers-color-scheme: dark", 1)[1]
    assert "--bg: #0C0C0E" in dark and "--accent: #2FD3B0" in dark


def test_editorial_tokens_match_reference():
    css = _read("theme-editorial.css")
    for snippet in ("--bg: #F7F6F2", "--surface: #FFFEFA", "--text: #20201E",
                    "--accent: #7668E8", "Instrument Serif", "DM Sans"):
        assert snippet in css, f"editorial theme lost reference value {snippet!r}"
    assert 'html[data-theme="editorial"]' in css


def test_no_old_theme_hex_anywhere_in_frontend():
    offenders = []
    for path in FRONTEND.rglob("*"):
        if path.is_file() and path.suffix in (".css", ".js", ".html"):
            text = path.read_text(encoding="utf-8")
            for hexv in OLD_THEME_HEXES:
                if hexv in text:
                    offenders.append(f"{path.name}: {hexv}")
    assert not offenders, f"old trust-blue theme remnants: {offenders}"


def test_base_stylesheet_has_no_theme_tokens():
    """styles.css must stay theme-agnostic: tokens live in the theme files."""
    css = _read("styles.css")
    root = css.split("}", 1)[0]
    assert "--color-primary:" not in root and "--bg:" not in root


def test_shell_wires_themes_and_switcher():
    html = _read("index.html")
    assert 'data-theme="geist"' in html            # default theme
    assert "oe_theme" in html                       # pre-paint boot script
    assert "theme-geist.css" in html and "theme-editorial.css" in html
    assert "js/theme.js" in html
    assert html.count('data-theme-opt=') >= 2       # sidebar switcher options
    assert "Geist" in html and "Editorial" in html


def test_theme_js_persists_locally_and_via_api():
    js = _read("js/theme.js")
    assert "localStorage.setItem('oe_theme'" in js
    assert "/api/settings/general" in js
    assert "setTheme" in js and "syncThemeFromServer" in js


def test_theme_assets_served(client):
    for url in ("/theme-geist.css", "/theme-editorial.css", "/js/theme.js", "/styles.css"):
        resp = client.get(url)
        assert resp.status_code == 200, f"{url} -> {resp.status_code}"
    home = client.get("/")
    assert home.status_code == 200
    assert 'data-theme="geist"' in home.text and "theme-editorial.css" in home.text


def test_theme_choice_persists_via_settings_api(auth_client):
    client, headers, _user = auth_client
    resp = client.put("/api/settings/general",
                      json={"data": {"theme": "editorial"}}, headers=headers)
    assert resp.status_code == 200, resp.text
    got = client.get("/api/settings/general", headers=headers)
    assert got.status_code == 200
    assert got.json()["general"]["theme"] == "editorial"
    # Restore the default so the shared session user is left as found.
    resp = client.put("/api/settings/general",
                      json={"data": {"theme": "geist"}}, headers=headers)
    assert resp.status_code == 200
    got = client.get("/api/settings/general", headers=headers)
    assert got.json()["general"]["theme"] == "geist"
