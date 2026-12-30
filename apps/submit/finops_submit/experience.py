"""Customers' experiences of a provider: what a visitor writes on the price page, kept until the owner has read it.

A visitor names a provider, says what they run there and for how long, gives three marks out of five and a few
lines. Nothing is shown before the owner approves it (finops_submit.app), and what is approved is written to the
site as experiences.json, which the price page reads as it reads prices.json. Sarfeh cannot check that a writer
really is a customer; the page says so, and that is why nothing appears unread.

A provider answers under an experience: its answer is sent with a company email, waits for the owner like the
experience did, and the owner is told whether that email is at the provider's own website.

One SQLite file beside the reader's state. A visitor's address is never stored: only a keyed hash of it, enough to
show the owner that two experiences came from the same place and to stop one address writing about a provider twice.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from .form import EMAIL, FormError, _err, website_host
from .textcheck import flags

#: what the writer runs at the provider
SERVICES = ("server_small", "server_medium", "server_large", "paas", "other")
#: how long they have been a customer
TENURES = ("under_3_months", "3_to_12_months", "over_a_year")
#: what is marked, each from 1 (bad) to 5 (good)
MARKS = ("stability", "support", "billing")
STATUSES = ("pending", "approved", "rejected", "removed")
NAME_CHARS, TEXT_MIN, TEXT_MAX, REPLY_MAX = (2, 40), 20, 400, 600
#: a provider's averages are shown from this many experiences on: one angry or one glowing note is not an average
AVERAGE_FROM = 3
#: one address writes about one provider once in this long
ONCE_IN = timedelta(days=30)

SCHEMA = """
CREATE TABLE IF NOT EXISTS experiences (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    decided_at TEXT,
    provider_id TEXT NOT NULL,
    name TEXT NOT NULL,
    service TEXT NOT NULL,
    tenure TEXT NOT NULL,
    stability INTEGER NOT NULL,
    support INTEGER NOT NULL,
    billing INTEGER NOT NULL,
    text TEXT NOT NULL,
    flags TEXT NOT NULL,
    address_hash TEXT NOT NULL,
    reply TEXT,
    replied_at TEXT,
    reply_waiting TEXT
);
CREATE INDEX IF NOT EXISTS experiences_created ON experiences (created_at);
CREATE INDEX IF NOT EXISTS experiences_address ON experiences (address_hash, provider_id);
"""


def _clean(value: Any) -> str:
    return " ".join(str(value).split()) if isinstance(value, str) else ""


def validate(raw: Any, provider_ids: set[str]) -> dict[str, Any]:
    """The cleaned experience, or FormError listing every problem (keyed by field, in both languages)."""
    if not isinstance(raw, dict):
        raise FormError([_err("", "داده فرم خوانا نیست.", "The form data isn't readable.")])
    errors: list[dict[str, str]] = []
    provider_id = raw.get("provider_id")
    if not isinstance(provider_id, str) or provider_id not in provider_ids:
        errors.append(_err("provider_id", "این ارائه‌دهنده در صرفه نیست.", "Sarfeh doesn't list this provider."))
    name = _clean(raw.get("name"))
    if not NAME_CHARS[0] <= len(name) <= NAME_CHARS[1]:
        errors.append(_err("name", "نام را بنویسید (۲ تا ۴۰ حرف).", "Write a name (2 to 40 characters)."))
    text = _clean(raw.get("text"))
    if len(text) < TEXT_MIN:
        errors.append(_err("text", "تجربه‌تان را در دست‌کم ۲۰ حرف بنویسید.", "Write at least 20 characters."))
    elif len(text) > TEXT_MAX:
        errors.append(_err("text", "متن از ۴۰۰ حرف بیشتر است.", "The text is longer than 400 characters."))
    if raw.get("service") not in SERVICES:
        errors.append(_err("service", "بگویید چه سرویسی دارید.", "Say which service you use."))
    if raw.get("tenure") not in TENURES:
        errors.append(_err("tenure", "بگویید چند وقت است مشتری‌اید.", "Say how long you've been a customer."))
    for mark in MARKS:
        value = raw.get(mark)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
            errors.append(_err(mark, "از ۱ تا ۵ نمره بدهید.", "Give a mark from 1 to 5."))
    if errors:
        raise FormError(errors)
    return {"provider_id": provider_id, "name": name, "text": text, "service": raw["service"], "tenure": raw["tenure"],
            **{mark: raw[mark] for mark in MARKS}}


def validate_reply(raw: Any) -> dict[str, str]:
    """A provider's answer as sent from the page, cleaned, or FormError."""
    if not isinstance(raw, dict):
        raise FormError([_err("", "داده فرم خوانا نیست.", "The form data isn't readable.")])
    errors: list[dict[str, str]] = []
    name, email, text = _clean(raw.get("name")), _clean(raw.get("email")), _clean(raw.get("text"))
    if not NAME_CHARS[0] <= len(name) <= 60:
        errors.append(_err("name", "نام و سمت خود را بنویسید.", "Write your name and role."))
    if not EMAIL.match(email) or len(email) > 200:
        errors.append(_err("email", "ایمیل شرکت را درست بنویسید.", "Write your company email correctly."))
    if len(text) < 10:
        errors.append(_err("text", "پاسخ را بنویسید.", "Write the answer."))
    elif len(text) > REPLY_MAX:
        errors.append(_err("text", "پاسخ از ۶۰۰ حرف بیشتر است.", "The answer is longer than 600 characters."))
    if errors:
        raise FormError(errors)
    return {"name": name, "email": email.lower(), "text": text}


def email_at(email: str, website: str | None) -> bool:
    """Whether the email is at the website's own domain (or a part of it): support@liara.ir for liara.ir."""
    host = website_host(website or "")
    domain = email.rpartition("@")[2].lower()
    return bool(host) and (domain == host or domain.endswith("." + host))


_SET = "UPDATE experiences SET status = ?, decided_at = ? WHERE id = ? AND status "
#: which experiences a decision applies to
_DECIDE = {"approved": _SET + "IN ('pending', 'rejected')", "rejected": _SET + "= 'pending'",
           "removed": _SET + "= 'approved'"}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Experiences:
    def __init__(self, state_dir: Path) -> None:
        self.state_dir = state_dir
        self.path = state_dir / "experiences.db"
        with closing(self._db()) as db, db:
            db.executescript(SCHEMA)

    def _db(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def address_hash(self, address: str) -> str:
        """The address as it is kept: keyed with a secret of this server's own (made once), so the file alone
        doesn't give anyone's address back."""
        key_file = self.state_dir / "experience-key"
        if not key_file.exists():
            fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(secrets.token_hex(32))
        key = key_file.read_text(encoding="utf-8").strip().encode()
        return hmac.new(key, address.encode(), hashlib.sha256).hexdigest()[:32]

    def already(self, address_hash: str, provider_id: str) -> bool:
        """Whether this address wrote about this provider within ONCE_IN (and it wasn't turned down)."""
        since = (datetime.now(UTC) - ONCE_IN).isoformat(timespec="seconds")
        with closing(self._db()) as db:
            row = db.execute("SELECT 1 FROM experiences WHERE address_hash = ? AND provider_id = ? AND created_at >= ? "
                             "AND status IN ('pending', 'approved') LIMIT 1", (address_hash, provider_id, since)).fetchone()
        return row is not None

    def create(self, form: dict[str, Any], address_hash: str) -> dict[str, Any]:
        eid = secrets.token_urlsafe(9).replace("-", "x").replace("_", "y")
        found = flags(form["name"], form["text"], state_dir=self.state_dir)
        with closing(self._db()) as db, db:
            db.execute(
                "INSERT INTO experiences (id, status, created_at, provider_id, name, service, tenure, stability, "
                "support, billing, text, flags, address_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid, "pending", _now(), form["provider_id"], form["name"], form["service"], form["tenure"],
                 form["stability"], form["support"], form["billing"], form["text"], json.dumps(found), address_hash))
        return self.get(eid)

    def get(self, eid: str) -> dict[str, Any] | None:
        with closing(self._db()) as db:
            row = db.execute("SELECT * FROM experiences WHERE id = ?", (eid,)).fetchone()
        return _row(row) if row else None

    def all(self) -> list[dict[str, Any]]:
        """Every experience, newest first, each with how many others came from the same address."""
        with closing(self._db()) as db:
            rows = db.execute(
                "SELECT e.*, (SELECT COUNT(*) FROM experiences o WHERE o.address_hash = e.address_hash) - 1 "
                "AS same_address FROM experiences e ORDER BY created_at DESC LIMIT 1000").fetchall()
        return [_row(r) for r in rows]

    def decide(self, eid: str, status: str) -> bool:
        """Approve or turn down a waiting experience (a turned-down one can still be approved), or take an approved
        one off the page. Returns whether this call changed it."""
        with closing(self._db()) as db, db:
            return db.execute(_DECIDE[status], (status, _now(), eid)).rowcount == 1

    def reply(self, eid: str, text: str | None) -> bool:
        """Set (or, with None, take away) the provider's answer under an approved experience."""
        with closing(self._db()) as db, db:
            cur = db.execute("UPDATE experiences SET reply = ?, replied_at = ? WHERE id = ? AND status = 'approved'",
                             (text, _now() if text else None, eid))
            return cur.rowcount == 1

    def reply_waiting(self, eid: str, answer: dict[str, Any] | None) -> bool:
        """Keep a provider's answer for the owner to read (a newer one takes the place of one still waiting), or,
        with None, drop the one that waits."""
        with closing(self._db()) as db, db:
            cur = db.execute("UPDATE experiences SET reply_waiting = ? WHERE id = ? AND status = 'approved'",
                             (json.dumps(answer, ensure_ascii=False) if answer else None, eid))
            return cur.rowcount == 1

    def publish_reply(self, eid: str) -> bool:
        """Put the answer that waits under its experience."""
        exp = self.get(eid)
        if not exp or not exp["reply_waiting"] or not self.reply(eid, exp["reply_waiting"]["text"]):
            return False
        return self.reply_waiting(eid, None)

    def public(self) -> dict[str, Any]:
        """What the price page shows: the approved experiences of each provider, newest first, and its averages
        once there are AVERAGE_FROM of them. No address, no flag, no status: only what was approved to be read."""
        with closing(self._db()) as db:
            rows = db.execute("SELECT * FROM experiences WHERE status = 'approved' ORDER BY created_at DESC").fetchall()
        providers: dict[str, dict[str, Any]] = {}
        for r in rows:
            item = {"id": r["id"], "name": r["name"], "written_on": r["created_at"][:10], "service": r["service"],
                    "tenure": r["tenure"], **{m: r[m] for m in MARKS}, "text": r["text"],
                    "reply": {"text": r["reply"], "written_on": r["replied_at"][:10]} if r["reply"] else None}
            providers.setdefault(r["provider_id"], {"count": 0, "average": None, "items": []})["items"].append(item)
        for p in providers.values():
            p["count"] = len(p["items"])
            if p["count"] >= AVERAGE_FROM:
                p["average"] = {m: _average([i[m] for i in p["items"]]) for m in MARKS}
        return {"schema": 1, "average_from": AVERAGE_FROM, "providers": providers}

    def write_public(self, www_dir: Path) -> None:
        """Put experiences.json on the site, whole or not at all."""
        target = www_dir / "experiences.json"
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(json.dumps(self.public(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(target)


def _average(marks: list[int]) -> str:
    """The mean to one decimal, halves rounding up, as a string: the page shows it and never works on it."""
    return str((Decimal(sum(marks)) / Decimal(len(marks))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["flags"] = json.loads(d["flags"])
    d["reply_waiting"] = json.loads(d["reply_waiting"]) if d.get("reply_waiting") else None
    d.pop("address_hash", None)
    return d
