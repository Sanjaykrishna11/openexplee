"""Optional external-tool adapters. Each detects absence and returns a clear
status dict — these functions NEVER raise.

- gosom (google-maps-scraper): HTTP API at GOSOM_API_URL
  (default http://localhost:8080/api/v1/jobs). Runs only on the user's own
  machine (Google Maps scraping is a Local Engine concern).
- theHarvester: GPL-2.0 sidecar invoked as a separate process via its CLI.
- JobSpy: optional python library (`pip install jobspy`).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

import httpx

from ..crawl.extract import find_emails


def _gosom_base() -> str:
    return os.environ.get("GOSOM_API_URL", "http://localhost:8080/api/v1/jobs").rstrip("/")


def gosom_status() -> dict:
    base = _gosom_base()
    try:
        resp = httpx.get(base, timeout=4.0, trust_env=False)
        return {"available": resp.status_code < 500, "url": base,
                "status_code": resp.status_code}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "url": base,
                "error": f"gosom API unreachable: {exc}"}


def gosom_search(query: str, location: str = "") -> dict:
    status = gosom_status()
    if not status["available"]:
        return {"available": False, "error": status.get("error", "gosom not available"),
                "results": []}
    try:
        payload = {"keywords": [query], "lang": "en", "email": True}
        if location:
            payload["location"] = location
        resp = httpx.post(_gosom_base(), json=payload, timeout=15.0, trust_env=False)
        resp.raise_for_status()
        return {"available": True, "job": resp.json(), "results": [],
                "note": "gosom job created; poll the gosom API for results"}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"gosom search failed: {exc}", "results": []}


def _harvester_cmd() -> list[str] | None:
    exe = shutil.which("theHarvester")
    if exe:
        return [exe]
    # Fall back to the module form when the package is importable.
    try:
        import importlib.util
        if importlib.util.find_spec("theHarvester") is not None:
            import sys
            return [sys.executable, "-m", "theHarvester"]
    except Exception:  # noqa: BLE001
        pass
    return None


def theharvester_status() -> dict:
    cmd = _harvester_cmd()
    if cmd is None:
        return {"available": False,
                "error": "theHarvester not installed (no CLI on PATH, package not importable)"}
    return {"available": True, "command": " ".join(cmd)}


def theharvester_run(domain: str) -> dict:
    cmd = _harvester_cmd()
    if cmd is None:
        return {"available": False,
                "error": "theHarvester not installed (sidecar absent)", "emails": [],
                "names": [], "hosts": []}
    try:
        proc = subprocess.run(
            cmd + ["-d", domain, "-b", "duckduckgo,bing,crtsh"],
            capture_output=True, text=True, timeout=120,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        return {"available": True, "error": "theHarvester timed out after 120s",
                "emails": [], "names": [], "hosts": []}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"theHarvester failed: {exc}",
                "emails": [], "names": [], "hosts": []}
    emails = find_emails(out)
    hosts = sorted(set(re.findall(rf"[a-zA-Z0-9.-]+\.{re.escape(domain)}", out)))
    names = sorted(set(re.findall(r"^\s*[*+-]\s+([A-Z][a-z]+ [A-Z][a-z]+)\s*$", out, re.M)))
    return {"available": True, "domain": domain, "emails": emails, "names": names,
            "hosts": hosts, "raw_tail": out[-2000:]}


def jobspy_status() -> dict:
    try:
        import jobspy  # noqa: F401
        return {"available": True, "version": getattr(jobspy, "__version__", "unknown")}
    except ImportError:
        return {"available": False,
                "error": "JobSpy not installed (pip install jobspy)"}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"JobSpy import failed: {exc}"}


def jobspy_search(term: str, location: str = "") -> dict:
    status = jobspy_status()
    if not status["available"]:
        return {"available": False, "error": status["error"], "results": []}
    try:
        from jobspy import scrape_jobs
        df = scrape_jobs(search_term=term, location=location or None,
                         results_wanted=20, hours_old=168)
        rows = json.loads(df.to_json(orient="records")) if df is not None else []
        return {"available": True, "results": rows}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"JobSpy search failed: {exc}", "results": []}


def adapters_status() -> dict:
    return {"gosom": gosom_status(), "theharvester": theharvester_status(),
            "jobspy": jobspy_status()}
