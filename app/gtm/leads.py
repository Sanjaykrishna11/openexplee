"""Leads: CRUD, CSV export, and the segment hunt loop
(AI_Find_Customer pattern: queries -> search -> enrich -> dedupe by domain ->
score via provider rubric -> insert; stop conditions checked every round:
target_lead_count reached, max_rounds exhausted, or new leads in a round
below min_new_leads).
"""
from __future__ import annotations

import csv
import io
import json
from urllib.parse import urlparse

from ._common import jload, now, parse_json, provider, rowdict


def _decode(row) -> dict | None:
    d = rowdict(row)
    if d is None:
        return None
    d["raw"] = jload(d.get("raw"), {})
    return d


def create_lead(segment_id: int, data: dict) -> dict:
    from app.db import get_conn
    ts = now()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO leads (segment_id, kind, name, domain, website, email, phone, "
            "title, company_name, location, source, score, score_reason, raw, status, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (segment_id, data.get("kind", "company"), data.get("name", ""),
             data.get("domain", ""), data.get("website", ""), data.get("email", ""),
             data.get("phone", ""), data.get("title", ""), data.get("company_name", ""),
             data.get("location", ""), data.get("source", ""), data.get("score"),
             data.get("score_reason", ""), json.dumps(data.get("raw") or {}, default=str),
             data.get("status", "new"), ts, ts),
        )
        lid = cur.lastrowid
    return get_lead(lid)


def get_lead(lead_id: int) -> dict | None:
    from app.db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    return _decode(row)


def list_leads(segment_id: int | None = None, project_id: int | None = None) -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        if segment_id is not None:
            rows = conn.execute(
                "SELECT * FROM leads WHERE segment_id = ? ORDER BY score DESC, id DESC",
                (segment_id,)).fetchall()
        elif project_id is not None:
            rows = conn.execute(
                "SELECT l.* FROM leads l JOIN segments s ON s.id = l.segment_id "
                "WHERE s.project_id = ? ORDER BY l.score DESC, l.id DESC",
                (project_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM leads ORDER BY id DESC").fetchall()
    return [_decode(r) for r in rows]


def update_lead(lead_id: int, data: dict) -> dict | None:
    from app.db import get_conn
    allowed = {"kind", "name", "domain", "website", "email", "phone", "title",
               "company_name", "location", "source", "score", "score_reason", "status"}
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    if "raw" in data and data["raw"] is not None:
        updates["raw"] = json.dumps(data["raw"], default=str)
    if not updates:
        return get_lead(lead_id)
    updates["updated_at"] = now()
    set_sql = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        conn.execute(f"UPDATE leads SET {set_sql} WHERE id = ?",
                     (*updates.values(), lead_id))
    return get_lead(lead_id)


def delete_lead(lead_id: int) -> bool:
    from app.db import get_conn
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
    return cur.rowcount > 0


def leads_to_csv(leads: list[dict]) -> str:
    buf = io.StringIO()
    fields = ["id", "segment_id", "kind", "name", "domain", "website", "email",
              "phone", "title", "company_name", "location", "source", "score",
              "score_reason", "status", "created_at"]
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for lead in leads:
        writer.writerow(lead)
    return buf.getvalue()


def export_leads_csv(segment_id: int | None = None, project_id: int | None = None) -> str:
    return leads_to_csv(list_leads(segment_id=segment_id, project_id=project_id))


def _score_lead(prov, segment: dict, company: dict) -> tuple[float, str]:
    prompt = (
        "Score this lead against the ICP below (lead scoring rubric: fit, "
        "access, opportunity, readiness). "
        "Return ONLY JSON {\"score\": 0-100, \"reason\": \"plain-language reason\"}.\n"
        f"ICP: pain={segment.get('pain')};"
        f"positive_criteria={segment.get('positive_criteria')}; "
        f"negative_criteria={segment.get('negative_criteria')}; "
        f"target_company_size={segment.get('target_company_size')}\n"
        f"Company: {json.dumps(company, default=str)[:1500]}"
    )
    try:
        data = parse_json(prov.chat([{"role": "user", "content": prompt}], json_mode=True))
    except Exception:  # noqa: BLE001
        data = None
    if data and isinstance(data.get("score"), (int, float)):
        return float(data["score"]), str(data.get("reason", ""))
    return 50.0, "Default score (provider returned no rubric verdict)."


def run_segment_search(segment_id: int, prov=None) -> dict:
    """The hunt loop. Returns counts: {segment_id, rounds, found, inserted,
    total_leads, stop_reason}."""
    from ..search.enrich import enrich_company
    from ..search.router import search
    from . import segments as segments_mod

    prov = prov or provider()
    segment = segments_mod.get_segment(segment_id)
    if segment is None:
        raise ValueError(f"segment {segment_id} not found")
    target = int(segment.get("target_lead_count") or 50)
    max_rounds = int(segment.get("max_rounds") or 5)
    min_new = int(segment.get("min_new_leads") or 1)

    from app.db import get_conn
    with get_conn() as conn:
        existing = {r["domain"] for r in conn.execute(
            "SELECT domain FROM leads WHERE segment_id = ?", (segment_id,)).fetchall()
            if r["domain"]}
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM leads WHERE segment_id = ?", (segment_id,)
        ).fetchone()["c"]

    keywords = segment.get("keywords") or []
    queries_base = list(keywords) if keywords else [segment.get("name", "")]
    geo = segment.get("target_geo") or ""
    criteria = segment.get("positive_criteria") or []
    queries: list[str] = []
    for kw in queries_base:
        queries.append(f"{kw} companies {geo}".strip())
        for crit in criteria[:2]:
            queries.append(f"{kw} {crit}".strip())
    if not queries:
        queries = [segment.get("name", "companies")]

    inserted_total = 0
    found_total = 0
    rounds_run = 0
    stop_reason = "max_rounds reached"
    for round_idx in range(max_rounds):
        if total >= target:
            stop_reason = "target_lead_count reached"
            break
        rounds_run += 1
        query = queries[round_idx % len(queries)]
        results = search(query, limit=10)
        found_total += len(results)
        new_this_round = 0
        for res in results:
            if total >= target:
                break
            domain = (urlparse(res.url).hostname or "").lower().removeprefix("www.")
            if not domain or domain in existing:
                continue
            existing.add(domain)
            try:
                enriched = enrich_company(res.url, prov)
            except Exception:  # noqa: BLE001
                enriched = {}
            company = {
                "name": enriched.get("name") or res.title,
                "domain": domain,
                "website": res.url,
                "description": enriched.get("description") or res.snippet,
                "industry": enriched.get("industry", ""),
                "services": enriched.get("services", []),
            }
            score, reason = _score_lead(prov, segment, company)
            emails = enriched.get("emails") or []
            phones = enriched.get("phones") or []
            create_lead(segment_id, {
                "kind": "company",
                "name": company["name"],
                "company_name": company["name"],
                "domain": domain,
                "website": res.url,
                "email": emails[0] if emails else "",
                "phone": phones[0] if phones else "",
                "location": enriched.get("location", "") if isinstance(enriched, dict) else "",
                "source": f"search:{res.source_provider or 'unknown'}",
                "score": score,
                "score_reason": reason,
                "raw": {"search_result": res.to_dict(), "enriched": enriched},
                "status": "new",
            })
            new_this_round += 1
            total += 1
        inserted_total += new_this_round
        if total >= target:
            stop_reason = "target_lead_count reached"
            break
        if new_this_round < min_new:
            stop_reason = f"only {new_this_round} new leads in round {rounds_run} (< min_new_leads {min_new})"
            break
    return {"segment_id": segment_id, "rounds": rounds_run, "found": found_total,
            "inserted": inserted_total, "total_leads": total, "stop_reason": stop_reason}
