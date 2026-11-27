"""Audit log writer — opens its own connection via app.db."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .db import get_conn


def log(user_id, action: str, detail=None) -> None:
    """Insert one audit_log row. Never raises (auditing must not break work)."""
    try:
        if detail is None:
            detail_text = ""
        elif isinstance(detail, str):
            detail_text = detail
        else:
            detail_text = json.dumps(detail, default=str)
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO audit_log (user_id, action, detail, created_at) "
                "VALUES (?, ?, ?, ?)",
                (user_id, action, detail_text,
                 datetime.now(timezone.utc).isoformat()),
            )
    except Exception:
        pass
