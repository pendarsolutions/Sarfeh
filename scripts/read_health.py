"""Each provider's run of failed reads, and telling the owner when one that reads fine stops reading.

Server.ir's page changed on 2026-12-06 and every read after it failed for ten days without anyone noticing: the
refresh printed "failed, kept last good rows" twice a day into a log nobody reads, and the page went on showing the
old prices with their date. This keeps a record beside the state (read-health.json) of each provider's reads:

    {"schema": 1, "providers": {"serverir": {"last_ok": "...", "run": "failed", "count": 3, "since": "...",
                                             "last_error": "ParseError: ...", "alerted_at": 3}}}

and says so, once, when:

* a provider with a good live read on record fails FAILURES_BEFORE_ALERT runs in a row (a day and a half at two runs
  a day), then again every REMIND_EVERY failed runs (a week) while it goes on. A provider never read live
  (ArvanCloud and HostIran, behind browser checks) never has a good read on record, so its expected failures say
  nothing;
* a read is held for review (prices moved more than the guardrail allows): nothing changes on the page until someone
  approves it, so it needs a person;
* a read removes more than half of a provider's rows: it is applied (on 2026-12-16 Server.ir really went from 36
  plans to 10), but a parser that half-breaks would look the same;
* a provider that was reported reads again.

"Says so" is a line in the log, `{"alert": "price_read", ...}` on stderr like the installations' `price_sync` alert,
and a Telegram message to the owner when admin-notify.json beside the state names a bot and a chat (the file the
price submissions service already uses). The admin page (/sarfeh/admin/) shows the same record.

Only live reads count: a copy saved from a browser (--saved) or a price file (--import) says nothing about whether the
provider's page can be read.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA = 1
FAILURES_BEFORE_ALERT = 3
REMIND_EVERY = 14
#: a read that removes more than this share of a provider's rows, and at least MANY_REMOVED_MIN of them
MANY_REMOVED_SHARE = 0.5
MANY_REMOVED_MIN = 5


def path_for(state_path: Path) -> Path:
    return state_path.with_name("read-health.json")


def load(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema": SCHEMA, "providers": {}}
    health = json.loads(path.read_text(encoding="utf-8"))
    if health.get("schema") != SCHEMA:
        raise SystemExit(f"{path}: unknown schema {health.get('schema')}")
    return health


def save(path: Path, health: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(health, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def update(health: dict[str, Any], reports: list[dict[str, Any]], at: datetime,
           names: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Add one run's reports (refresh_prices.refresh) to `health` in place. Returns the alerts this run raises, each
    {"alert": "price_read", "provider_id", "kind", "text"} where kind is failing / held / many_removed / recovered."""
    names = names or {}
    now = at.isoformat(timespec="seconds")
    alerts: list[dict[str, Any]] = []
    for r in reports:
        pid = r["provider_id"]
        name = names.get(pid, pid)
        rec = health["providers"].setdefault(pid, {"last_ok": None, "run": None, "count": 0, "since": None,
                                                   "last_error": None, "alerted_at": None})
        kind = "failed" if r["status"] == "failed" else "held" if r["status"] == "quarantined" and not r["applied"] \
            else None
        if kind is None:
            if rec["run"] and rec["alerted_at"]:
                alerts.append(_alert(pid, "recovered", f"✅ صرفه: قیمت‌های {name} دوباره خوانده شد "
                                                       f"(پس از {rec['count']} اجرای ناموفق از {rec['since'][:10]})."))
            rec.update(last_ok=now, run=None, count=0, since=None, last_error=None, alerted_at=None)
            removed = sum(1 for c in r.get("changes", []) if c["kind"] == "removed")
            before = r.get("rows_before") or 0
            if r["applied"] and removed >= MANY_REMOVED_MIN and before and removed / before > MANY_REMOVED_SHARE:
                alerts.append(_alert(pid, "many_removed", f"⚠️ صرفه: خواندن {name} {removed} پلن از {before} پلن را "
                                                          f"برداشت. اگر صفحه‌اش واقعاً این‌طور است، کاری لازم نیست؛ "
                                                          f"وگرنه خواننده را بررسی کنید."))
            continue
        if rec["run"] != kind:
            rec.update(run=kind, count=0, since=now, alerted_at=None)
        rec["count"] += 1
        rec["last_error"] = (r.get("error") or "; ".join(r.get("warnings") or []))[:300] or None
        due = (rec["alerted_at"] is None or rec["count"] - rec["alerted_at"] >= REMIND_EVERY)
        if kind == "failed" and rec["last_ok"] and rec["count"] >= FAILURES_BEFORE_ALERT and due:
            rec["alerted_at"] = rec["count"]
            alerts.append(_alert(pid, "failing", f"❌ صرفه: قیمت‌های {name} در {rec['count']} اجرای پشت‌سرهم خوانده "
                                                 f"نشد (از {rec['since'][:10]}). صفحه قیمت‌های {rec['last_ok'][:10]} "
                                                 f"را نشان می‌دهد.\n{rec['last_error']}"))
        elif kind == "held" and due:
            rec["alerted_at"] = rec["count"]
            alerts.append(_alert(pid, "held", f"⏸ صرفه: تغییر قیمت‌های {name} بیش از حد مجاز است و تا تأیید "
                                              f"منتشر نمی‌شود (refresh_prices.py --approve {pid}).\n"
                                              f"{rec['last_error']}"))
    return alerts


def _alert(pid: str, kind: str, text: str) -> dict[str, Any]:
    return {"alert": "price_read", "provider_id": pid, "kind": kind, "text": text}


def send(alerts: list[dict[str, Any]], state_dir: Path, post: Any = None) -> int:
    """Log each alert on stderr and send it to the owner's Telegram when admin-notify.json is set up. Returns how many
    were sent. A failed message is logged by the kind of error only: the token is in the request's address."""
    for a in alerts:
        print(json.dumps({k: a[k] for k in ("alert", "provider_id", "kind")} | {"text": a["text"]},
                         ensure_ascii=False), file=sys.stderr)
    settings_file = state_dir / "admin-notify.json"
    if not alerts or not settings_file.exists():
        return 0
    try:
        tg = json.loads(settings_file.read_text(encoding="utf-8")).get("telegram") or {}
    except (OSError, ValueError):
        print("admin-notify.json isn't readable JSON", file=sys.stderr)
        return 0
    if not (tg.get("token") and tg.get("chat_id")):
        return 0
    sent = 0
    for a in alerts:
        try:
            (post or _post)(tg["token"], tg["chat_id"], a["text"])
            sent += 1
        except Exception as exc:  # noqa: BLE001 - a message that fails never stops the refresh
            print(f"owner alert not sent: {type(exc).__name__}", file=sys.stderr)
    return sent


def _post(token: str, chat_id: str, text: str) -> None:
    import httpx

    r = httpx.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=15,
                   data={"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"})
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}")


def summary(health: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """What the admin page shows: each provider's record as kept."""
    return {pid: dict(rec) for pid, rec in sorted(health.get("providers", {}).items())}
