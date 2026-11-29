"""Submissions on disk: one SQLite file beside the reader's state, and each uploaded spreadsheet as sent."""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

#: how long an email confirmation link works
VERIFY_FOR = timedelta(days=2)
STATUSES = ("unverified", "pending", "approved", "rejected")

SCHEMA = """
CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    verified_at TEXT,
    decided_at TEXT,
    email TEXT NOT NULL,
    token_hash TEXT,
    token_expires TEXT,
    form TEXT NOT NULL,
    plans TEXT NOT NULL,
    warnings TEXT NOT NULL,
    file_name TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    admin_note TEXT,
    result TEXT
);
CREATE INDEX IF NOT EXISTS submissions_created ON submissions (created_at);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, state_dir: Path) -> None:
        self.dir = state_dir / "submissions"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = state_dir / "submissions.db"
        with closing(self._db()) as db, db:
            db.executescript(SCHEMA)

    def _db(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def create(self, form: dict[str, Any], plans: list[dict[str, Any]], warnings: list[dict[str, Any]],
               file_name: str, data: bytes, provider_id: str, *, verify: bool) -> tuple[dict[str, Any], str | None]:
        """Store a submission and its file. With `verify`, it waits for its email to be confirmed and the token for
        the link is returned (only its hash is kept); otherwise it's ready for review at once."""
        sid = secrets.token_urlsafe(9).replace("-", "x").replace("_", "y")
        token = secrets.token_urlsafe(32) if verify else None
        ext = ".csv" if file_name.lower().endswith((".csv", ".txt")) else ".xlsx"
        (self.dir / f"{sid}{ext}").write_bytes(data)
        now = datetime.now(UTC)
        with closing(self._db()) as db, db:
            db.execute(
                "INSERT INTO submissions (id, status, created_at, email, token_hash, token_expires, form, plans, "
                "warnings, file_name, file_sha256, provider_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (sid, "unverified" if verify else "pending", now.isoformat(timespec="seconds"),
                 form["contact"]["email"], _hash(token) if token else None,
                 (now + VERIFY_FOR).isoformat(timespec="seconds") if token else None,
                 json.dumps(form, ensure_ascii=False), json.dumps(plans, ensure_ascii=False),
                 json.dumps(warnings, ensure_ascii=False), file_name[:200], hashlib.sha256(data).hexdigest(),
                 provider_id))
        return self.get(sid), token

    def verify(self, token: str) -> dict[str, Any] | None:
        """Confirm the submission this link belongs to (once, within VERIFY_FOR). Returns it, or None."""
        with closing(self._db()) as db, db:
            row = db.execute("SELECT id, token_expires FROM submissions WHERE token_hash = ? AND status = 'unverified'",
                             (_hash(token),)).fetchone()
            if row is None or datetime.fromisoformat(row["token_expires"]) < datetime.now(UTC):
                return None
            db.execute("UPDATE submissions SET status = 'pending', verified_at = ?, token_hash = NULL WHERE id = ?",
                       (_now(), row["id"]))
        return self.get(row["id"])

    def unverify_to_pending(self, sid: str) -> None:
        """The confirmation email couldn't be sent: the request goes to review unconfirmed rather than wait forever."""
        with closing(self._db()) as db, db:
            db.execute("UPDATE submissions SET status = 'pending', token_hash = NULL WHERE id = ? AND status = 'unverified'",
                       (sid,))

    def get(self, sid: str) -> dict[str, Any] | None:
        with closing(self._db()) as db:
            row = db.execute("SELECT * FROM submissions WHERE id = ?", (sid,)).fetchone()
        return _row(row) if row else None

    def all(self) -> list[dict[str, Any]]:
        with closing(self._db()) as db:
            rows = db.execute("SELECT * FROM submissions ORDER BY created_at DESC LIMIT 500").fetchall()
        return [_row(r) for r in rows]

    def decide(self, sid: str, status: str, *, provider_id: str | None = None, admin_note: str | None = None,
               result: dict[str, Any] | None = None) -> bool:
        """Mark a submission approved or rejected, unless it already was. Returns whether this call decided it."""
        with closing(self._db()) as db, db:
            cur = db.execute(
                "UPDATE submissions SET status = ?, decided_at = ?, provider_id = COALESCE(?, provider_id), "
                "admin_note = ?, result = ? WHERE id = ? AND status IN ('unverified', 'pending')",
                (status, _now(), provider_id, admin_note, json.dumps(result, ensure_ascii=False) if result else None,
                 sid))
            return cur.rowcount == 1


def _row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    for key in ("form", "plans", "warnings", "result"):
        d[key] = json.loads(d[key]) if d.get(key) else None
    d.pop("token_hash", None)
    d.pop("token_expires", None)
    return d
