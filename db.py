"""Base de datos SQLite local. Todo queda en tu computadora (carpeta data/)."""
import json
import os
import sqlite3
from contextlib import contextmanager

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "jobhunter.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT,
    external_id TEXT,
    title TEXT,
    company TEXT,
    location TEXT,
    url TEXT,
    description TEXT,
    apply_email TEXT,
    score INTEGER DEFAULT 0,
    reason TEXT DEFAULT '',
    status TEXT DEFAULT 'new',   -- new | ready | sent | dismissed
    letter TEXT DEFAULT '',
    subject TEXT DEFAULT '',
    created TEXT DEFAULT CURRENT_TIMESTAMP,
    sent_at TEXT,
    UNIQUE(source, external_id)
);
"""


def init():
    os.makedirs(DATA_DIR, exist_ok=True)
    with conn() as c:
        c.executescript(SCHEMA)


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def get_json(key, default=None):
    with conn() as c:
        row = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else (default if default is not None else {})


def set_json(key, value):
    with conn() as c:
        c.execute(
            "INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )


def add_job(job):
    """Inserta una oferta si no existe. Devuelve el id o None si ya estaba."""
    with conn() as c:
        cur = c.execute(
            """INSERT OR IGNORE INTO jobs
               (source, external_id, title, company, location, url, description, apply_email)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                job["source"], str(job["external_id"]), job["title"], job.get("company", ""),
                job.get("location", ""), job.get("url", ""), job.get("description", ""),
                job.get("apply_email", ""),
            ),
        )
        return cur.lastrowid if cur.rowcount else None


def get_job(job_id):
    with conn() as c:
        row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return dict(row) if row else None


def list_jobs(status=None):
    q = "SELECT * FROM jobs"
    args = ()
    if status and status != "all":
        q += " WHERE status=?"
        args = (status,)
    q += " ORDER BY score DESC, id DESC LIMIT 300"
    with conn() as c:
        return [dict(r) for r in c.execute(q, args).fetchall()]


def update_job(job_id, **fields):
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*fields.values(), job_id))
