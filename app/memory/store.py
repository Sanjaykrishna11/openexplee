"""MemoryStore — persistent memory over the `memories` table.

Scopes: short (conversation), long, agent, business, user_pref, website,
email, contact, task. Kinds are free-form strings.

Search is FTS5-first (memories_fts) with a LIKE fallback. Optional semantic
search uses the configured provider's embed() when available and silently
falls back to FTS otherwise.
"""

from __future__ import annotations

import hashlib
import math
import re
import sqlite3
from datetime import datetime, timezone

from app.db import get_conn

SCOPES = {
    "short",
    "long",
    "agent",
    "business",
    "user_pref",
    "website",
    "email",
    "contact",
    "task",
}

_EDITABLE = {"scope", "owner", "agent", "kind", "title", "content", "source", "expires_at"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _dedupe_hash(scope: str, owner: str, kind: str, title: str, content: str) -> str:
    raw = f"{scope}|{owner or ''}|{kind}|{_normalize(title)} {_normalize(content)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _row_to_dict(row) -> dict:
    return dict(row)


class MemoryStore:
    """CRUD + search over the memories table."""

    # ------------------------------------------------------------------ add
    def add(
        self,
        scope: str,
        owner: str,
        agent: str,
        kind: str,
        title: str,
        content: str,
        source: str = "",
        expires_at: str | None = None,
    ) -> int:
        """Insert a memory; on dedupe_hash collision, touch updated_at and
        return the existing id."""
        if scope not in SCOPES:
            raise ValueError(f"unknown memory scope: {scope!r}")
        owner = owner or ""
        agent = agent or ""
        kind = kind or "note"
        dedupe = _dedupe_hash(scope, owner, kind, title, content)
        now = _now()
        with get_conn() as conn:
            existing = conn.execute(
                "SELECT id FROM memories WHERE dedupe_hash = ?", (dedupe,)
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE memories SET updated_at = ? WHERE id = ?",
                    (now, existing["id"]),
                )
                conn.commit()
                return int(existing["id"])
            try:
                cur = conn.execute(
                    """
                    INSERT INTO memories
                        (scope, owner, agent, kind, title, content, source,
                         dedupe_hash, created_at, updated_at, expires_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (scope, owner, agent, kind, title, content, source or "",
                     dedupe, now, now, expires_at),
                )
                conn.commit()
                return int(cur.lastrowid)
            except sqlite3.IntegrityError:
                row = conn.execute(
                    "SELECT id FROM memories WHERE dedupe_hash = ?", (dedupe,)
                ).fetchone()
                if row:
                    conn.execute(
                        "UPDATE memories SET updated_at = ? WHERE id = ?",
                        (now, row["id"]),
                    )
                    conn.commit()
                    return int(row["id"])
                raise

    # ------------------------------------------------------------------ get
    def get(self, memory_id: int) -> dict | None:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM memories WHERE id = ?", (memory_id,)
            ).fetchone()
        return _row_to_dict(row) if row else None

    # ----------------------------------------------------------------- list
    def list(
        self,
        scope: str | None = None,
        owner: str | None = None,
        agent: str | None = None,
        kind: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        clauses, params = [], []
        if scope:
            clauses.append("scope = ?")
            params.append(scope)
        if owner is not None:
            clauses.append("owner = ?")
            params.append(owner)
        if agent is not None:
            clauses.append("agent = ?")
            params.append(agent)
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with get_conn() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) AS c FROM memories{where}", params
            ).fetchone()["c"]
            rows = conn.execute(
                f"SELECT * FROM memories{where} ORDER BY updated_at DESC, id DESC "
                "LIMIT ? OFFSET ?",
                params + [int(limit), int(offset)],
            ).fetchall()
        return {"items": [_row_to_dict(r) for r in rows], "total": int(total)}

    # --------------------------------------------------------------- update
    def update(self, memory_id: int, **fields) -> dict | None:
        fields = {k: v for k, v in fields.items() if k in _EDITABLE and v is not None}
        current = self.get(memory_id)
        if current is None:
            return None
        if not fields:
            return current
        if "scope" in fields and fields["scope"] not in SCOPES:
            raise ValueError(f"unknown memory scope: {fields['scope']!r}")
        merged = {**current, **fields}
        fields["dedupe_hash"] = _dedupe_hash(
            merged["scope"], merged["owner"], merged["kind"],
            merged["title"], merged["content"],
        )
        fields["updated_at"] = _now()
        assignments = ", ".join(f"{k} = ?" for k in fields)
        with get_conn() as conn:
            try:
                conn.execute(
                    f"UPDATE memories SET {assignments} WHERE id = ?",
                    list(fields.values()) + [memory_id],
                )
                conn.commit()
            except sqlite3.IntegrityError as exc:
                raise ValueError(
                    "update would duplicate an existing memory (dedupe_hash collision)"
                ) from exc
        return self.get(memory_id)

    # --------------------------------------------------------------- delete
    def delete(self, memory_id: int) -> bool:
        with get_conn() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            conn.commit()
            return cur.rowcount > 0

    def delete_scope(self, scope: str, owner: str | None = None) -> int:
        with get_conn() as conn:
            if owner is None:
                cur = conn.execute("DELETE FROM memories WHERE scope = ?", (scope,))
            else:
                cur = conn.execute(
                    "DELETE FROM memories WHERE scope = ? AND owner = ?", (scope, owner)
                )
            conn.commit()
            return int(cur.rowcount)

    # ---------------------------------------------------------------- stats
    def stats(self) -> dict:
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT scope, COUNT(*) AS c FROM memories GROUP BY scope"
            ).fetchall()
            total = conn.execute("SELECT COUNT(*) AS c FROM memories").fetchone()["c"]
        by_scope = {s: 0 for s in sorted(SCOPES)}
        for r in rows:
            by_scope[r["scope"]] = int(r["c"])
        return {"by_scope": by_scope, "total": int(total)}

    # --------------------------------------------------------------- search
    def search(self, query: str, scope: str | None = None, limit: int = 20) -> list[dict]:
        """FTS5 MATCH first; LIKE fallback. Rows returned as dicts with rank."""
        query = (query or "").strip()
        if not query:
            return []
        results = self._search_fts(query, scope, limit)
        if results is None:  # FTS unavailable / bad query syntax
            results = self._search_like(query, scope, limit)
        return results

    def _search_fts(self, query: str, scope: str | None, limit: int) -> list[dict] | None:
        words = [w for w in re.split(r"\s+", query) if w]
        if not words:
            return []
        match = " AND ".join('"' + w.replace('"', '""') + '"' for w in words)
        sql = (
            "SELECT m.*, bm25(memories_fts) AS rank "
            "FROM memories_fts JOIN memories m ON m.id = memories_fts.rowid "
            "WHERE memories_fts MATCH ?"
        )
        params: list = [match]
        if scope:
            sql += " AND m.scope = ?"
            params.append(scope)
        sql += " ORDER BY rank LIMIT ?"
        params.append(int(limit))
        try:
            with get_conn() as conn:
                rows = conn.execute(sql, params).fetchall()
            return [_row_to_dict(r) for r in rows]
        except sqlite3.Error:
            return None

    def _search_like(self, query: str, scope: str | None, limit: int) -> list[dict]:
        like = f"%{query}%"
        sql = (
            "SELECT *, 0.0 AS rank FROM memories "
            "WHERE (title LIKE ? OR content LIKE ?)"
        )
        params: list = [like, like]
        if scope:
            sql += " AND scope = ?"
            params.append(scope)
        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(int(limit))
        with get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_row_to_dict(r) for r in rows]

    # ------------------------------------------------------- semantic search
    def semantic_search(
        self, query: str, scope: str | None = None, limit: int = 20
    ) -> list[dict]:
        """Cosine-rank memories using provider.embed() when available;
        gracefully falls back to FTS search when it is not."""
        try:
            from app.providers.registry import get_provider

            provider = get_provider()
        except Exception:
            return self.search(query, scope=scope, limit=limit)
        embed = getattr(provider, "embed", None)
        if embed is None:
            return self.search(query, scope=scope, limit=limit)

        candidates = self.list(scope=scope, limit=200)["items"]
        if not candidates:
            return []
        try:
            texts = [query] + [
                f"{c.get('title', '')}\n{c.get('content', '')}" for c in candidates
            ]
            vectors = None
            try:
                batch = embed(texts)  # contract shape: list[str] -> list[vec] | None
                if isinstance(batch, (list, tuple)) and len(batch) == len(texts):
                    vectors = [[float(x) for x in v] if v else None for v in batch]
            except Exception:
                vectors = None
            if vectors is None:
                vectors = [_embed_one(embed, t) for t in texts]
            query_vec = vectors[0] if vectors else None
            if query_vec is None:
                return self.search(query, scope=scope, limit=limit)
            scored = []
            for cand, vec in zip(candidates, vectors[1:]):
                if vec is None:
                    continue
                scored.append((cand, _cosine(query_vec, vec)))
            if not scored:
                return self.search(query, scope=scope, limit=limit)
        except Exception:
            return self.search(query, scope=scope, limit=limit)
        scored.sort(key=lambda pair: pair[1], reverse=True)
        out = []
        for cand, score in scored[: int(limit)]:
            row = dict(cand)
            row["rank"] = -float(score)  # lower rank = better, FTS-style
            row["score"] = float(score)
            out.append(row)
        return out

    # ------------------------------------------------------------- summarize
    def summarize_scope(self, scope: str, owner: str) -> dict | None:
        """Summarize all memories in a scope/owner into one kind='summary'
        memory, replacing older summaries for that scope/owner."""
        from app.providers.registry import get_provider

        items = self.list(scope=scope, owner=owner, limit=200)["items"]
        items = [i for i in items if i.get("kind") != "summary"]
        if not items:
            return None
        body = "\n\n".join(
            f"[{i.get('kind', 'note')}] {i.get('title', '')}: {i.get('content', '')}"
            for i in items
        )
        provider = get_provider()
        summary = provider.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "You summarize stored memories into a compact briefing. "
                        "Keep concrete facts, names, numbers and decisions. "
                        "Write plain prose, no preamble."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Summarize these '{scope}' memories:\n\n{body[:12000]}",
                },
            ]
        )
        summary = (summary or "").strip()
        if not summary:
            return None
        # Replace older summaries for this scope/owner.
        with get_conn() as conn:
            conn.execute(
                "DELETE FROM memories WHERE scope = ? AND owner = ? AND kind = 'summary'",
                (scope, owner or ""),
            )
            conn.commit()
        new_id = self.add(
            scope=scope,
            owner=owner or "",
            agent="system",
            kind="summary",
            title=f"Summary: {scope}",
            content=summary,
            source="summarize_scope",
        )
        return self.get(new_id)

    # ---------------------------------------------------------------- prune
    def prune_expired(self) -> int:
        with get_conn() as conn:
            cur = conn.execute(
                "DELETE FROM memories WHERE expires_at IS NOT NULL AND expires_at < ?",
                (_now(),),
            )
            conn.commit()
            return int(cur.rowcount)


# --------------------------------------------------------------------- utils
def _embed_one(embed_fn, text: str):
    """Call provider embed() tolerantly: list-in/list-out or str-in/vec-out."""
    try:
        result = embed_fn([text])
        if isinstance(result, (list, tuple)) and result and isinstance(
            result[0], (list, tuple)
        ):
            return [float(x) for x in result[0]]
        if isinstance(result, (list, tuple)) and result and isinstance(
            result[0], (int, float)
        ):
            return [float(x) for x in result]
    except TypeError:
        pass
    try:
        result = embed_fn(text)
        if isinstance(result, (list, tuple)) and result and isinstance(
            result[0], (int, float)
        ):
            return [float(x) for x in result]
    except Exception:
        return None
    return None


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)
