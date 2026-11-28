"""Scout-pattern email finder ($0): detect the domain's email pattern from
addresses published on its website, generate candidates for a person, and
verify with an SMTP RCPT probe (catch-all aware).

MX lookup: dnspython (dns.resolver) is NOT in requirements, so when it is not
importable we fall back to a DNS-over-HTTPS MX query against
cloudflare-dns.com (application/dns-json). If both fail (offline/tests) the
finder degrades to pattern_only / unknown — it never crashes.

WARNING: bulk SMTP probing can get the sender IP blacklisted. Probes are
throttled to at most 5/second and kept sequential on purpose.
"""
from __future__ import annotations

import random
import re
import smtplib
import string
import time
from urllib.parse import urlparse

import httpx

from ..crawl.extract import find_emails

_PROBE_INTERVAL = 0.2  # >= 5 probes/sec throttle
_last_probe = 0.0

# Most common corporate patterns, in rough frequency order.
PATTERNS: list[tuple[str, str]] = [
    ("first.last", "{first}.{last}"),
    ("firstlast", "{first}{last}"),
    ("f.last", "{f}{last}"),
    ("first", "{first}"),
    ("flast", "{f}{last}"),
    ("first_last", "{first}_{last}"),
    ("first.l", "{first}.{l}"),
    ("last.first", "{last}.{first}"),
    ("f_last", "{f}_{last}"),
    ("lastf", "{last}{f}"),
]


def _clean(part: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (part or "").lower())


def _apply(fmt: str, first: str, last: str) -> str:
    return (fmt.replace("{first}", first).replace("{last}", last)
               .replace("{f}", first[:1]).replace("{l}", last[:1]))


def generate_candidates(first: str, last: str, domain: str) -> list[dict]:
    first, last, domain = _clean(first), _clean(last), (domain or "").lower().strip()
    out: list[dict] = []
    seen: set[str] = set()
    for name, fmt in PATTERNS:
        local = _apply(fmt, first, last)
        if not local or local[0] in "._" or local[-1] in "._":
            # Skip malformed locals (".@domain", "_@domain", "first.@domain").
            continue
        email = f"{local}@{domain}"
        if email not in seen:
            seen.add(email)
            out.append({"email": email, "pattern": name})
    return out


def _detect_pattern(emails: list[str], first: str, last: str) -> str | None:
    """If a known person's address is among the published emails, infer the
    pattern name from it."""
    first, last = _clean(first), _clean(last)
    if not first:
        return None
    for email in emails:
        local = email.split("@")[0].lower()
        for name, fmt in PATTERNS:
            if _apply(fmt, first, last) == local:
                return name
    return None


def _site_emails(domain: str) -> list[str]:
    """Fetch the domain homepage + /contact and harvest published emails."""
    from ..crawl.crawler import USER_AGENT, check_url_allowed
    found: list[str] = []
    for path in ("", "/contact", "/contact-us", "/about"):
        url = f"https://{domain}{path}"
        allowed, _ = check_url_allowed(url)
        if not allowed:
            continue
        try:
            resp = httpx.get(url, headers={"User-Agent": USER_AGENT},
                             timeout=6.0, follow_redirects=True, trust_env=False)
            if resp.status_code < 400:
                for e in find_emails(resp.text):
                    if e.endswith("@" + domain) and e not in found:
                        found.append(e)
        except Exception:  # noqa: BLE001
            continue
    return found


def lookup_mx(domain: str) -> list[str]:
    """MX hosts for a domain: dnspython if importable, else DNS-over-HTTPS
    (cloudflare-dns.com dns-json). Empty list when neither works."""
    try:
        import dns.resolver  # type: ignore
        answers = dns.resolver.resolve(domain, "MX", lifetime=5.0)
        hosts = sorted(((r.preference, str(r.exchange).rstrip(".")) for r in answers))
        return [h for _pref, h in hosts]
    except ImportError:
        pass
    except Exception:  # noqa: BLE001
        return []
    try:
        resp = httpx.get("https://cloudflare-dns.com/dns-query",
                         params={"name": domain, "type": "MX"},
                         headers={"Accept": "application/dns-json"}, timeout=6.0, trust_env=False)
        resp.raise_for_status()
        data = resp.json()
        answers = []
        for ans in data.get("Answer", []):
            parts = str(ans.get("data", "")).split()
            if len(parts) == 2:
                answers.append((int(parts[0]), parts[1].rstrip(".")))
        answers.sort()
        return [h for _p, h in answers]
    except Exception:  # noqa: BLE001
        return []


def _smtp_rcpt(mx_host: str, email: str, timeout: float = 6.0) -> int | None:
    """One RCPT probe. Returns the SMTP code, or None when unreachable."""
    global _last_probe
    wait = _PROBE_INTERVAL - (time.time() - _last_probe)
    if wait > 0:
        time.sleep(wait)
    _last_probe = time.time()
    try:
        with smtplib.SMTP(mx_host, 25, timeout=max(0.5, timeout)) as smtp:
            smtp.helo("openexplee.local")
            smtp.mail("verify@openexplee.local")
            code, _msg = smtp.rcpt(email)
            return int(code)
    except Exception:  # noqa: BLE001
        return None


def verify_email_smtp(email: str, budget_seconds: float = 5.0) -> dict:
    """SMTP verification with catch-all detection: first probe a random
    address on the domain — if the server accepts that too, the domain is
    catch-all and no address can be truly verified.

    The whole probe is capped at *budget_seconds* (default 5s): each RCPT
    probe gets only the remaining budget, and if the budget runs out before
    the real probe the result is "unknown" with an explicit timeout note."""
    deadline = time.monotonic() + max(0.5, budget_seconds)

    def _remaining() -> float:
        return deadline - time.monotonic()

    domain = email.split("@")[-1].lower()
    mx_hosts = lookup_mx(domain)
    if not mx_hosts:
        return {"email": email, "status": "unknown", "mx": [], "catch_all": None,
                "note": "no MX records found (or DNS unavailable)"}
    mx = mx_hosts[0]
    random_local = "oe-verify-" + "".join(random.choices(string.ascii_lowercase + string.digits, k=10))
    random_code = _smtp_rcpt(mx, f"{random_local}@{domain}", timeout=_remaining())
    if random_code is None:
        return {"email": email, "status": "unknown", "mx": mx_hosts, "catch_all": None,
                "note": "SMTP server unreachable"}
    if _remaining() <= 0:
        return {"email": email, "status": "unknown", "mx": mx_hosts,
                "catch_all": random_code in (250, 251),
                "note": "SMTP probe timed out (5s cap)"}
    catch_all = random_code in (250, 251)
    code = _smtp_rcpt(mx, email, timeout=_remaining())
    if code is None:
        status = "unknown"
    elif catch_all:
        status = "catch_all"
    elif code in (250, 251):
        status = "verified"
    elif code in (550, 551, 553):
        status = "invalid"
    else:
        status = "unknown"
    return {"email": email, "status": status, "mx": mx_hosts,
            "catch_all": catch_all, "smtp_code": code}


ROLE_LOCALS = ["contact", "hello", "info", "support"]


def find_role_emails(domain: str, verify: bool = True,
                     verify_timeout: float = 5.0) -> dict:
    """Role-address lookup for a domain when no person name is known: try
    contact@ / hello@ / info@ / support@, verify each within the time cap,
    and return the best verdict. Never raises."""
    domain = (domain or "").lower().strip()
    if domain.startswith(("http://", "https://")):
        domain = urlparse(domain).hostname or domain
    note = "No person name given — looked up role addresses instead."
    candidates = [{"email": f"{local}@{domain}", "pattern": "role"}
                  for local in ROLE_LOCALS if domain]
    if not candidates:
        return {"email": "", "confidence": 0, "status": "unknown",
                "pattern": "role", "mode": "role", "note": note,
                "candidates": []}
    if not verify:
        best = candidates[0]
        return {"email": best["email"], "confidence": 30, "status": "pattern_only",
                "pattern": "role", "mode": "role", "note": note,
                "candidates": candidates}
    best: dict | None = None
    rank = {"verified": 4, "catch_all": 3, "unknown": 2, "pattern_only": 2,
            "invalid": 1}
    for cand in candidates:
        verdict = verify_email_smtp(cand["email"], budget_seconds=verify_timeout)
        status = verdict["status"]
        if status == "unknown" and verdict.get("mx"):
            status = "pattern_only"
        confidence = {"verified": 95, "catch_all": 60, "pattern_only": 30,
                      "unknown": 20, "invalid": 5}.get(status, 20)
        entry = {"email": cand["email"], "confidence": confidence,
                 "status": status, "pattern": "role", "mode": "role",
                 "note": note, "candidates": candidates, "verify": verdict}
        if best is None or rank.get(status, 0) > rank.get(best["status"], 0):
            best = entry
        if status == "verified":
            break
    return best or {"email": "", "confidence": 0, "status": "unknown",
                    "pattern": "role", "mode": "role", "note": note,
                    "candidates": candidates}


def find_email(first: str, last: str, domain: str, verify: bool = True,
               verify_timeout: float = 5.0) -> dict:
    """Best-guess email for a person at a domain.

    Returns {email, confidence 0-100, status, pattern} where status is one of
    verified | catch_all | pattern_only | invalid | unknown.

    When BOTH first and last are blank there is no person to guess for, so
    this switches to role mode (find_role_emails) instead of generating
    malformed candidates like ".@domain".
    """
    domain = (domain or "").lower().strip()
    if domain.startswith(("http://", "https://")):
        domain = urlparse(domain).hostname or domain
    if not _clean(first) and not _clean(last):
        return find_role_emails(domain, verify=verify, verify_timeout=verify_timeout)
    candidates = generate_candidates(first, last, domain)
    if not candidates:
        return {"email": "", "confidence": 0, "status": "unknown", "pattern": ""}

    # Pattern detection from addresses already published on the site.
    site_emails = []
    try:
        site_emails = _site_emails(domain)
    except Exception:  # noqa: BLE001
        site_emails = []
    detected = None
    # Try to detect from any published address whose local part structure we
    # can match against common patterns generically (first token based).
    for e in site_emails:
        local = e.split("@")[0]
        if "." in local:
            detected = detected or "first.last"
        elif "_" in local:
            detected = detected or "first_last"
    exact = _detect_pattern(site_emails, first, last)
    if exact:
        detected = exact
        for cand in candidates:
            if cand["pattern"] == exact:
                candidates.remove(cand)
                candidates.insert(0, cand)
                break

    best = candidates[0]
    base_conf = 55 if detected else 30
    if not verify:
        return {"email": best["email"], "confidence": base_conf,
                "status": "pattern_only", "pattern": best["pattern"],
                "candidates": candidates}
    verdict = verify_email_smtp(best["email"], budget_seconds=verify_timeout)
    status = verdict["status"]
    confidence = {"verified": 95, "catch_all": 60, "invalid": 5,
                  "unknown": base_conf}.get(status, base_conf)
    if status == "unknown":
        status = "pattern_only" if verdict.get("mx") else "unknown"
    return {"email": best["email"], "confidence": confidence, "status": status,
            "pattern": best["pattern"], "candidates": candidates, "verify": verdict}


def find_for_domain(domain: str, names: list) -> list[dict]:
    """find_email for a list of names — each item is 'First Last' or a
    (first, last) pair. Sequential (SMTP throttle is global)."""
    out: list[dict] = []
    for item in names or []:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            first, last = str(item[0]), str(item[1])
        else:
            parts = str(item).split()
            first = parts[0] if parts else ""
            last = parts[-1] if len(parts) > 1 else ""
        out.append({"name": f"{first} {last}".strip(), **find_email(first, last, domain)})
    return out
