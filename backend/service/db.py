# -*- coding: utf-8 -*-
"""Database access layer: PostgreSQL with automatic SQLite fallback.

Account, session token, class-record metadata, and DPDP privacy records are stored in SQL;
large blobs like audio/whiteboard/per-sentence jsonl stay in records/ files.

The DSN is read from the EECLASS_DB_DSN environment variable:
    - If set to postgresql://...: connects to PostgreSQL (with pool if available)
    - If not set or set to sqlite:///...: connects to embedded SQLite in records/eeclass.db
"""
import atexit
import os
import re
import sqlite3
import threading

_HAVE_PSYCOPG = False
try:
    import psycopg
    _HAVE_PSYCOPG = True
    try:
        from psycopg_pool import ConnectionPool
        _HAVE_POOL = True
    except Exception:
        ConnectionPool = None
        _HAVE_POOL = False
except Exception:
    psycopg = None
    ConnectionPool = None
    _HAVE_POOL = False


def _dsn() -> str:
    dsn = os.environ.get("EECLASS_DB_DSN")
    if dsn:
        return dsn
    if os.environ.get("ALLOW_CROSS_BORDER_TRANSFER", "").strip().lower() in {"true", "1", "yes", "on"}:
        return os.environ.get("SUPABASE_DB_URL") or "sqlite:///eeclass.db"
    return "sqlite:///eeclass.db"


def _sqlite_path() -> str:
    dsn = _dsn()
    if dsn.startswith("sqlite:///"):
        p = dsn[len("sqlite:///"):].strip()
        if p and p != ":memory:":
            return os.path.abspath(p)
    default_dir = os.path.normpath(os.path.join(os.path.dirname(__file__), "records"))
    records_dir = os.environ.get("EECLASS_RECORDS_DIR", default_dir)
    os.makedirs(records_dir, exist_ok=True)
    return os.environ.get("EECLASS_SQLITE_PATH", os.path.join(records_dir, "eeclass.db"))


_pool = None
_pool_lock = threading.Lock()
_use_sqlite_fallback = False
_sqlite_lock = threading.Lock()
_sqlite_conn = None


def get_pool():
    global _pool, _use_sqlite_fallback
    dsn = _dsn()
    if dsn.startswith("sqlite") or not _HAVE_POOL or not _HAVE_PSYCOPG:
        _use_sqlite_fallback = True
        return None
    if _pool is None:
        with _pool_lock:
            if _pool is None and not _use_sqlite_fallback:
                try:
                    _pool = ConnectionPool(
                        dsn, min_size=1, max_size=8, kwargs={"autocommit": False})
                    atexit.register(close_pool)
                except Exception:
                    _use_sqlite_fallback = True
                    _pool = None
    return _pool


def close_pool():
    global _pool
    if _pool is not None:
        try:
            _pool.close()
        except Exception:
            pass
        _pool = None


class _SqliteCursorWrapper:
    """Wraps sqlite3.Cursor to transparently translate %s placeholders and types."""

    def __init__(self, cursor):
        self._cur = cursor

    @property
    def rowcount(self):
        return self._cur.rowcount

    @property
    def description(self):
        return self._cur.description

    def execute(self, sql, params=None):
        if params is None:
            params = ()
        sql_trans = re.sub(r'(?<!%)(%s)', '?', sql)
        sql_trans = sql_trans.replace("DEFAULT now()", "DEFAULT (datetime('now'))")
        sql_trans = sql_trans.replace("now()", "datetime('now')")
        sql_trans = sql_trans.replace("timestamptz", "text")
        sql_trans = sql_trans.replace("jsonb", "text")
        sql_trans = sql_trans.replace("serial PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
        sql_trans = sql_trans.replace("double precision", "REAL")
        # Handle ALTER TABLE ADD COLUMN IF NOT EXISTS in sqlite
        if "ALTER TABLE" in sql_trans and "ADD COLUMN" in sql_trans:
            col_match = re.search(r"ALTER TABLE\s+(\w+)\s+ADD COLUMN(?:\s+IF NOT EXISTS)?\s+(\w+)\s+(\w+)", sql_trans, re.I)
            if col_match:
                tbl, col, ctype = col_match.groups()
                try:
                    cols = [r[1] for r in self._cur.execute(f"PRAGMA table_info({tbl})").fetchall()]
                    if col not in cols:
                        return self._cur.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {ctype}")
                except Exception:
                    pass
                return self
        return self._cur.execute(sql_trans, params)

    def executemany(self, sql, param_seq):
        sql_trans = re.sub(r'(?<!%)(%s)', '?', sql)
        sql_trans = sql_trans.replace("DEFAULT now()", "DEFAULT (datetime('now'))")
        sql_trans = sql_trans.replace("now()", "datetime('now')")
        return self._cur.executemany(sql_trans, param_seq)

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def fetchmany(self, size=None):
        return self._cur.fetchmany(size) if size else self._cur.fetchmany()

    def __iter__(self):
        return iter(self._cur)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        pass


class _SqliteConnWrapper:
    """Wraps sqlite3.Connection to provide a cursor() context manager and commit/rollback."""

    def __init__(self, conn):
        self._conn = conn

    def cursor(self):
        return _SqliteCursorWrapper(self._conn.cursor())

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        pass


def _get_sqlite_conn():
    global _sqlite_conn
    with _sqlite_lock:
        if _sqlite_conn is None:
            path = _sqlite_path()
            if path != ":memory:" and os.path.dirname(path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
            _sqlite_conn = sqlite3.connect(path, check_same_thread=False)
            _sqlite_conn.execute("PRAGMA foreign_keys = ON")
    return _sqlite_conn


class _ConnCtx:
    """Unified connection context manager: handles PG pool, PG direct, or SQLite fallback."""

    def __init__(self):
        dsn = _dsn()
        self._is_sqlite = dsn.startswith("sqlite") or not _HAVE_PSYCOPG
        self._cm = None
        self._conn = None

    def __enter__(self):
        global _use_sqlite_fallback
        if not self._is_sqlite and not _use_sqlite_fallback:
            try:
                pool = get_pool()
                if pool is not None:
                    self._cm = pool.connection()
                    self._conn = self._cm.__enter__()
                else:
                    self._conn = psycopg.connect(_dsn(), connect_timeout=2)
            except Exception:
                _use_sqlite_fallback = True
                self._is_sqlite = True

        if self._is_sqlite or _use_sqlite_fallback:
            raw_conn = _get_sqlite_conn()
            self._conn = _SqliteConnWrapper(raw_conn)
        return self._conn

    def __exit__(self, exc_type, exc, tb):
        if self._is_sqlite or _use_sqlite_fallback:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
            return False

        if self._cm is not None:
            return self._cm.__exit__(exc_type, exc, tb)
        try:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._conn.close()
        return False


def connection():
    """`with connection() as conn:` -- pool, direct PG, or SQLite, same interface."""
    return _ConnCtx()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    email   text PRIMARY KEY,
    name    text NOT NULL,
    role    text NOT NULL DEFAULT 'user',
    pw      text NOT NULL,
    created timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token   text PRIMARY KEY,
    email   text NOT NULL REFERENCES accounts(email) ON DELETE CASCADE,
    created double precision NOT NULL,
    last    double precision NOT NULL
);

-- Hashed deleted accounts: blocks re-registration for cooldown window without storing plaintext emails.
CREATE TABLE IF NOT EXISTS deleted_emails (
    email_hash text PRIMARY KEY,
    deleted_at double precision NOT NULL
);

CREATE TABLE IF NOT EXISTS recordings (
    sid         text PRIMARY KEY,
    title       text,
    owner       text,
    duration_s  double precision,
    course_id   text,
    summary     text,
    key_points  jsonb,
    has_summary boolean NOT NULL DEFAULT false,
    created     timestamptz,
    updated     timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE recordings ADD COLUMN IF NOT EXISTS meta jsonb;

CREATE TABLE IF NOT EXISTS tags (
    id    serial PRIMARY KEY,
    label text UNIQUE NOT NULL,
    color text
);

CREATE TABLE IF NOT EXISTS recording_tags (
    sid    text REFERENCES recordings(sid) ON DELETE CASCADE,
    tag_id int  REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (sid, tag_id)
);

-- DPDP Rule 3: Purpose-based itemised consent store
CREATE TABLE IF NOT EXISTS consents (
    id             serial PRIMARY KEY,
    user_key       text NOT NULL,
    purpose        text NOT NULL,
    granted        boolean NOT NULL,
    timestamp      double precision NOT NULL,
    notice_version text NOT NULL,
    language       text NOT NULL,
    ip_address     text
);

-- DPDP Section 9: Age verification and verifiable guardian consent
CREATE TABLE IF NOT EXISTS guardian_consents (
    id                  serial PRIMARY KEY,
    user_key            text NOT NULL,
    is_minor            boolean NOT NULL DEFAULT false,
    guardian_name       text,
    guardian_contact    text,
    verification_method text NOT NULL DEFAULT 'otp',
    verified            boolean NOT NULL DEFAULT false,
    otp_code            text,
    otp_expires         double precision,
    timestamp           double precision NOT NULL
);

-- DPDP Section 13: Data principal grievance redressal tickets
CREATE TABLE IF NOT EXISTS grievance_tickets (
    ticket_id    text PRIMARY KEY,
    user_key     text NOT NULL,
    subject      text NOT NULL,
    details      text NOT NULL,
    status       text NOT NULL DEFAULT 'submitted',
    created_at   double precision NOT NULL,
    updated_at   double precision NOT NULL,
    response     text,
    resolved_at  double precision
);

-- DPDP Section 14: Data principal nomination
CREATE TABLE IF NOT EXISTS nominations (
    user_key        text PRIMARY KEY,
    nominee_name    text NOT NULL,
    nominee_contact text NOT NULL,
    relationship    text,
    updated_at      double precision NOT NULL
);

-- DPDP Rule 18 & CERT-In: Append-only processing logs retained >= 1 year
CREATE TABLE IF NOT EXISTS processing_logs (
    id              serial PRIMARY KEY,
    timestamp       double precision NOT NULL,
    user_key        text,
    action          text NOT NULL,
    processor       text,
    data_categories text,
    cross_border    boolean NOT NULL DEFAULT false,
    details         text
);

-- DPDP Section 8(6) & CERT-In: Security breach register
CREATE TABLE IF NOT EXISTS breach_register (
    id               serial PRIMARY KEY,
    incident_id      text UNIQUE NOT NULL,
    timestamp        double precision NOT NULL,
    severity         text NOT NULL,
    description      text NOT NULL,
    data_categories  text,
    affected_count   integer DEFAULT 0,
    notified_board   boolean DEFAULT false,
    notified_cert_in boolean DEFAULT false,
    notified_users   boolean DEFAULT false,
    status           text NOT NULL DEFAULT 'investigating',
    resolution_notes text
);

-- DPDP Rule 8 / Retention: 48-hour prior deletion notifications
CREATE TABLE IF NOT EXISTS retention_warnings (
    id              serial PRIMARY KEY,
    user_key        text NOT NULL,
    sid             text NOT NULL,
    data_type       text NOT NULL,
    warn_timestamp  double precision NOT NULL,
    scheduled_purge double precision NOT NULL,
    acknowledged    boolean DEFAULT false
);
"""

_schema_done = False
_schema_lock = threading.Lock()


def reset_db_connection():
    global _sqlite_conn, _pool, _use_sqlite_fallback, _schema_done
    with _sqlite_lock:
        if _sqlite_conn is not None:
            try:
                _sqlite_conn.close()
            except Exception:
                pass
            _sqlite_conn = None
    with _pool_lock:
        if _pool is not None:
            try:
                _pool.close()
            except Exception:
                pass
            _pool = None
    _use_sqlite_fallback = False
    _schema_done = False

def init_schema(force: bool = False):
    if force:
        reset_db_connection()
    """Idempotent table creation. Safe to call on startup; runs once unless forced."""
    global _schema_done
    if _schema_done and not force:
        return
    with _schema_lock:
        if _schema_done and not force:
            return
        with connection() as conn:
            with conn.cursor() as cur:
                statements = [s.strip() for s in _SCHEMA.split(";") if s.strip()]
                for stmt in statements:
                    cur.execute(stmt)
        _schema_done = True
