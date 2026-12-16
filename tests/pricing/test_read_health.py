"""Telling the owner when a provider that reads fine stops reading (Server.ir failed ten days unnoticed in Dec 2026)."""

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
T0 = datetime(2026, 12, 6, 0, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def rh():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("read_health", ROOT / "scripts" / "read_health.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ok(pid="serverir", changes=(), before=10):
    return {"provider_id": pid, "status": "ok", "error": None, "warnings": [], "changes": list(changes),
            "applied": True, "rows_before": before}


def failed(pid="serverir", error="ParseError: product cards found but none had a price"):
    return {"provider_id": pid, "status": "failed", "error": error, "warnings": [], "changes": [], "applied": False}


def runs(rh, health, reports_per_run, start=T0):
    alerts = []
    for n, reports in enumerate(reports_per_run):
        alerts += rh.update(health, reports, start + timedelta(hours=12 * n), {"serverir": "سرور.آی‌آر"})
    return alerts


def test_a_provider_that_read_fine_is_reported_on_its_third_failure_in_a_row(rh):
    health = {"schema": 1, "providers": {}}
    alerts = runs(rh, health, [[ok()], [failed()], [failed()]])
    assert alerts == []  # two failures: a page that hiccups once or twice says nothing
    alerts = runs(rh, health, [[failed()]], start=T0 + timedelta(days=2))
    assert [a["kind"] for a in alerts] == ["failing"]
    text = alerts[0]["text"]
    assert "سرور.آی‌آر" in text and "2026-12-06" in text and "none had a price" in text
    rec = health["providers"]["serverir"]
    assert (rec["run"], rec["count"], rec["alerted_at"], rec["last_ok"][:10]) == ("failed", 3, 3, "2026-12-06")


def test_it_is_said_once_then_again_a_week_later_and_when_it_reads_again(rh):
    health = {"schema": 1, "providers": {}}
    alerts = runs(rh, health, [[ok()]] + [[failed()]] * 20)
    assert [a["kind"] for a in alerts] == ["failing", "failing"]  # the 3rd failed run, then the 17th
    assert health["providers"]["serverir"]["alerted_at"] == 17
    back = runs(rh, health, [[ok()]], start=T0 + timedelta(days=30))
    assert [a["kind"] for a in back] == ["recovered"]
    assert health["providers"]["serverir"]["run"] is None and health["providers"]["serverir"]["count"] == 0


def test_a_provider_never_read_live_says_nothing(rh):
    # ArvanCloud and HostIran sit behind browser checks: failing is what they do
    health = {"schema": 1, "providers": {}}
    blocked = failed("arvancloud", "SourceBlockedError: bot-challenge")
    assert runs(rh, health, [[blocked]] * 30) == []
    assert health["providers"]["arvancloud"]["count"] == 30  # still counted, for the admin page


def test_a_read_held_for_review_is_said_at_once(rh):
    health = {"schema": 1, "providers": {}}
    held = {**failed(), "status": "quarantined", "error": None,
            "warnings": ["median price movement 40.00% exceeds 25%; changes held for review"]}
    alerts = runs(rh, health, [[held], [held]])
    assert [a["kind"] for a in alerts] == ["held"]
    assert "--approve serverir" in alerts[0]["text"] and "40.00%" in alerts[0]["text"]


def test_a_read_that_removes_most_rows_is_applied_and_said(rh):
    health = {"schema": 1, "providers": {}}
    removed = [{"kind": "removed"}] * 26 + [{"kind": "new"}] * 6
    alerts = runs(rh, health, [[ok(changes=removed, before=36)]])
    assert [a["kind"] for a in alerts] == ["many_removed"] and "26" in alerts[0]["text"]
    assert runs(rh, health, [[ok(changes=[{"kind": "removed"}] * 4, before=6)]]) == []  # a few plans: normal


def test_alerts_go_to_the_log_and_the_owners_telegram(rh, tmp_path, capsys):
    alert = rh._alert("serverir", "failing", "❌ test")
    assert rh.send([alert], tmp_path) == 0  # no admin-notify.json: logged only
    logged = json.loads(capsys.readouterr().err.strip())
    assert (logged["alert"], logged["provider_id"], logged["kind"]) == ("price_read", "serverir", "failing")
    (tmp_path / "admin-notify.json").write_text(json.dumps({"telegram": {"token": "T0KEN", "chat_id": "42"}}))
    posted = []
    assert rh.send([alert], tmp_path, post=lambda token, chat, text: posted.append((chat, text))) == 1
    assert posted == [("42", "❌ test")]

    def down(token, chat, text):
        raise RuntimeError("https://api.telegram.org/botT0KEN/sendMessage unreachable")

    assert rh.send([alert], tmp_path, post=down) == 0
    assert "T0KEN" not in capsys.readouterr().err  # never the token, which is in the address


def test_the_refresh_counts_live_reads_and_sends_what_is_due(tmp_path):
    spec = importlib.util.spec_from_file_location("refresh_prices_health", ROOT / "scripts" / "refresh_prices.py")
    rp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rp)
    state_path = tmp_path / "prices-state.json"
    (tmp_path / "admin-notify.json").write_text(json.dumps({"telegram": {"token": "t", "chat_id": "1"}}))
    state = {"schema": 1, "providers": {}}
    posted = []
    post = lambda token, chat, text: posted.append(text)  # noqa: E731
    assert rp.check_reads([ok()], state_path, state, post) == 0
    for _ in range(3):
        rp.check_reads([failed()], state_path, state, post)
    assert len(posted) == 1 and "سرور" in posted[0]  # the provider's Persian name from the catalog
    saved = json.loads((tmp_path / "read-health.json").read_text(encoding="utf-8"))
    assert saved["providers"]["serverir"]["count"] == 3
