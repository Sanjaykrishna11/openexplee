"""SQLite access layer (stdlib sqlite3, WAL mode, no ORM).

get_conn() is a context manager yielding a connection with row_factory=Row,
foreign keys enabled and a busy timeout. The WAL journal mode itself is a
persistent property of the database file and is set ONCE in init_db() —
re-asserting it on every connection races other connections and can surface
as "database is locked" (notably on Windows).

Writers should prefer write_tx(): it serializes writers process-wide with a
threading lock and runs the block in a BEGIN IMMEDIATE transaction, so
check-then-write sequences are atomic and threads queue in Python instead
of fighting SQLite's single-writer lock until busy_timeout expires.
init_db() creates the full contract schema and is idempotent.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

from .config import settings

# Process-wide writer serialization for write_tx(). RLock so a thread may
# nest write transactions without self-deadlocking.
_WRITE_LOCK = threading.RLock()

SCHEMA_STATEMENTS: list[str] = [
    """CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        name TEXT,
        created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        token_hash TEXT NOT NULL,
        created_at TEXT,
        expires_at TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS idx_sessions_token_hash ON sessions(token_hash)",
    """CREATE TABLE IF NOT EXISTS app_settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS memories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scope TEXT,
        owner TEXT,
        agent TEXT,
        kind TEXT,
        title TEXT,
        content TEXT,
        source TEXT,
        dedupe_hash TEXT UNIQUE,
        created_at TEXT,
        updated_at TEXT,
        expires_at TEXT
    )""",
    """CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
        title, content, content='memories', content_rowid='id'
    )""",
    """CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
        INSERT INTO memories_fts(rowid, title, content)
        VALUES (new.id, new.title, new.content);
    END""",
    """CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
        INSERT INTO memories_fts(memories_fts, rowid, title, content)
        VALUES ('delete', old.id, old.title, old.content);
    END""",
    """CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
        INSERT INTO memories_fts(memories_fts, rowid, title, content)
        VALUES ('delete', old.id, old.title, old.content);
        INSERT INTO memories_fts(rowid, title, content)
        VALUES (new.id, new.title, new.content);
    END""",
    """CREATE TABLE IF NOT EXISTS contacts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT, email TEXT, company TEXT, role TEXT, notes TEXT,
        created_at TEXT, updated_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER REFERENCES users(id),
        name TEXT, website_url TEXT, domain TEXT, description TEXT, status TEXT,
        created_at TEXT, updated_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS project_docs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        title TEXT, content TEXT, source_url TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS goals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
        goal_type TEXT, goal_text TEXT, link TEXT, surface TEXT,
        created_at TEXT, updated_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS segments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
        name TEXT, pain TEXT, use_case TEXT, keywords TEXT,
        positive_criteria TEXT, negative_criteria TEXT, example_clients TEXT,
        decision_maker TEXT, target_geo TEXT, target_company_size TEXT,
        daily_limit_usd REAL, target_lead_count INTEGER, max_rounds INTEGER,
        min_new_leads INTEGER, status TEXT,
        created_at TEXT, updated_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS chat_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER, segment_id INTEGER, title TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS chat_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
        role TEXT, content TEXT, meta TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        segment_id INTEGER REFERENCES segments(id) ON DELETE CASCADE,
        kind TEXT, name TEXT, domain TEXT, website TEXT, email TEXT, phone TEXT,
        title TEXT, company_name TEXT, location TEXT, source TEXT,
        score REAL, score_reason TEXT, raw TEXT, status TEXT,
        created_at TEXT, updated_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS websites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER REFERENCES users(id),
        url TEXT, domain TEXT, status TEXT, pages_count INTEGER, error TEXT,
        last_indexed_at TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS crawl_pages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        website_id INTEGER NOT NULL REFERENCES websites(id) ON DELETE CASCADE,
        url TEXT, title TEXT, content TEXT, fetched_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS email_accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER REFERENCES users(id),
        label TEXT, email_address TEXT,
        smtp_host TEXT, smtp_port INTEGER, smtp_encryption TEXT,
        imap_host TEXT, imap_port INTEGER, imap_encryption TEXT,
        username TEXT, password_encrypted TEXT, is_default INTEGER DEFAULT 0,
        created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS email_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id INTEGER REFERENCES email_accounts(id) ON DELETE CASCADE,
        folder TEXT, uid TEXT, message_id TEXT, thread_key TEXT,
        subject TEXT, from_addr TEXT, to_addrs TEXT, cc_addrs TEXT,
        date TEXT, body_text TEXT, body_html TEXT, snippet TEXT,
        is_read INTEGER DEFAULT 0, is_starred INTEGER DEFAULT 0,
        has_attachments INTEGER DEFAULT 0,
        ai_summary TEXT, ai_category TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS email_attachments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        message_id INTEGER NOT NULL REFERENCES email_messages(id) ON DELETE CASCADE,
        filename TEXT, content_type TEXT, size INTEGER, storage_path TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS email_drafts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id INTEGER REFERENCES email_accounts(id) ON DELETE CASCADE,
        to_addrs TEXT, cc_addrs TEXT, subject TEXT, body TEXT,
        in_reply_to TEXT, status TEXT DEFAULT 'draft', created_by TEXT DEFAULT 'user',
        created_at TEXT, updated_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent TEXT, kind TEXT, title TEXT, payload TEXT,
        status TEXT DEFAULT 'queued', result TEXT, error TEXT,
        priority INTEGER DEFAULT 0, run_at TEXT,
        started_at TEXT, finished_at TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS task_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
        level TEXT, message TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS agent_configs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL, role TEXT, instructions TEXT, tools TEXT,
        enabled INTEGER DEFAULT 1, provider_pref TEXT,
        created_at TEXT, updated_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, action TEXT, detail TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS search_cache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query_hash TEXT UNIQUE, query TEXT, provider TEXT, results TEXT,
        created_at TEXT, expires_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS search_usage (
        provider TEXT, month TEXT, count INTEGER DEFAULT 0,
        PRIMARY KEY (provider, month)
    )""",
    """CREATE TABLE IF NOT EXISTS outreach_sequences (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        segment_id INTEGER REFERENCES segments(id) ON DELETE CASCADE,
        name TEXT, status TEXT, steps TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER REFERENCES leads(id) ON DELETE CASCADE,
        sequence_id INTEGER REFERENCES outreach_sequences(id) ON DELETE CASCADE,
        step_index INTEGER, to_addr TEXT, subject TEXT, body TEXT,
        status TEXT DEFAULT 'pending_approval',
        scheduled_at TEXT, sent_at TEXT, created_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS approvals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT, ref_id INTEGER, status TEXT DEFAULT 'pending',
        detail TEXT, created_at TEXT, decided_at TEXT
    )""",
]

DEFAULT_AGENTS: list[tuple[str, str, str]] = [
    ("scout", "Lead research", "Research companies and people matching a segment; write findings to memory."),
    ("writer", "Email/content drafting", "Draft outreach emails and content from segment context and memory."),
    ("sender", "Outreach sending (approval-gated)", "Send only approved outreach from the outbox; never send without approval."),
    ("handler", "Inbox reply handling", "Classify incoming replies and draft responses for approval."),
    ("analyst", "Scoring/analytics", "Score leads and summarise pipeline analytics."),
    ("gtm", "Segment building from chat", "Turn chat conversations into structured GTM segments."),
]


def _connect() -> sqlite3.Connection:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(settings.db_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    # Per-connection pragmas only. journal_mode is NOT set here: WAL is
    # persistent in the DB file and is enabled once by init_db().
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Yield a configured connection; commit on success, roll back on error."""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def write_tx() -> Iterator[sqlite3.Connection]:
    """Serialized write transaction (BEGIN IMMEDIATE).

    Takes the process-wide write lock first, so concurrent writers in this
    process queue on the Python lock instead of one of them stalling on
    SQLite's write lock until busy_timeout expires with "database is
    locked". BEGIN IMMEDIATE then takes SQLite's write lock up-front, which
    makes check-then-write sequences (e.g. the first-user COUNT(*) check in
    registration) atomic against other processes too. Commits on success,
    rolls back on error. Never nest a second connection's write inside a
    plain get_conn() block — that pattern self-deadlocks the same way.
    """
    with _WRITE_LOCK:
        conn = _connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


# Columns added after the original schema shipped. Fresh DBs get them via
# _apply_migrations too (the CREATE statements above stay as originally
# written), so old and new databases converge on the same shape.
_MIGRATIONS: dict[str, dict[str, str]] = {
    "email_accounts": {
        "project_id": "INTEGER REFERENCES projects(id) ON DELETE SET NULL",
        "display_name": "TEXT",
        "signature": "TEXT",
        "sync_enabled": "INTEGER DEFAULT 1",
        "sync_interval_minutes": "INTEGER DEFAULT 15",
        "last_sync_at": "TEXT",
        "last_error": "TEXT",
        "last_test_ok": "INTEGER",
        "last_test_at": "TEXT",
    },
    "websites": {
        "extraction_warning": "TEXT",
        "project_id": "INTEGER REFERENCES projects(id) ON DELETE SET NULL",
    },
    "projects": {
        "services": "TEXT",
        "target_audience": "TEXT",
        "tone_notes": "TEXT",
        "details": "TEXT",
        "research_status": "TEXT DEFAULT 'pending'",
        "research_error": "TEXT",
        "research_profile": "TEXT",
        "research_sources": "TEXT",
        "researched_at": "TEXT",
        "onboarding_status": "TEXT DEFAULT ''",
        "onboarding_answers": "TEXT",
    },
}


def _apply_migrations(conn) -> None:
    """Idempotently ADD COLUMN any migration column a table is missing.

    Tables that don't exist yet are skipped — creating tables is the
    schema's job (init_db); migrations only extend existing ones. (An
    old-shaped DB without a `websites` table must not crash the run.)
    """
    for table, columns in _MIGRATIONS.items():
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        if not existing:
            continue
        for column, ddl in columns.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db() -> None:
    """Create all tables (idempotent) and seed default agent configs."""
    from datetime import datetime, timezone

    # Enable WAL exactly once. The mode persists in the database file, so
    # every later connection inherits it without re-asserting the pragma.
    wal_conn = _connect()
    try:
        wal_conn.execute("PRAGMA journal_mode=WAL")
    finally:
        wal_conn.close()

    with get_conn() as conn:
        for stmt in SCHEMA_STATEMENTS:
            conn.execute(stmt)
        _apply_migrations(conn)
        now = datetime.now(timezone.utc).isoformat()
        for name, role, instructions in DEFAULT_AGENTS:
            conn.execute(
                "INSERT OR IGNORE INTO agent_configs "
                "(name, role, instructions, tools, enabled, created_at, updated_at) "
                "VALUES (?, ?, ?, '[]', 1, ?, ?)",
                (name, role, instructions, now, now),
            )
