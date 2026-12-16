"""A provider's submission from upload to the price page: confirm, review, approve (or reject), and what's guarded."""

import importlib.util
import io
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from finops_submit import notify
from finops_submit.app import Settings, create_app
from finops_submit.sheet import COLUMNS, TEMPLATE_ORDER

ROOT = Path(__file__).parents[2]
SECRET = "s3cret-from-nginx"
ADMIN = {"X-Sarfeh-Admin": SECRET}
HEADERS = {key: header for key, header, _ in COLUMNS}
FORM = {
    "company": {"name_fa": "ابر نمونه", "name_en": "Example Cloud", "website": "https://examplecloud.ir"},
    "contact": {"name": "Sara", "email": "sales@examplecloud.ir", "phone": "021-1234"},
    "terms": {"cpu": "dedicated", "traffic_mode": "quota_download", "overage_toman_per_gb": "900",
              "ipv4_included": 1, "ipv4_extra_toman": None, "vat_included": False},
    "note": "first time",
}


def sheet(rows=None):
    wb = Workbook()
    ws = wb.active
    ws.append([HEADERS[k] for k in TEMPLATE_ORDER])
    for r in rows or [["Cloud-1", 1, 2, 25, "NVMe", 400000, 500, "تهران", None],
                      ["Cloud-2", 2, 4, 50, "NVMe", 700000, 1000, "تهران", "https://examplecloud.ir/order/2"]]:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def rp():
    spec = importlib.util.spec_from_file_location("refresh_prices_for_submit", ROOT / "scripts" / "refresh_prices.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def env(tmp_path, rp, monkeypatch):
    state, www = tmp_path / "state", tmp_path / "www"
    state.mkdir()
    www.mkdir()
    (state / "admin-secret").write_text(SECRET + "\n")
    # the page's record already knows today's providers, as on the server: a new one gets its "joined" event
    feed = {"schema": 1, "events": []}
    rp.joined(feed, {"schema": 1, "providers": {}}, datetime.now(UTC))
    rp.price_feed.save(state / "price-changes.json", feed)
    sent = []
    monkeypatch.setattr(notify, "send_email", lambda d, to, subject, body: sent.append((to, subject, body)) or True)
    client = TestClient(create_app(Settings(state, www, "https://pendarsolutions.ir/sarfeh")))
    return client, state, www, sent


def submit(client, form=FORM, data=None):
    return client.post("/submissions", data={"data": json.dumps(form)},
                       files={"file": ("prices.xlsx", data or sheet(), "application/octet-stream")})


def test_a_new_provider_goes_from_upload_to_the_price_page_with_one_click(env):
    client, state, www, sent = env
    preview = client.post("/preview", data={"traffic_mode": "quota_download"},
                          files={"file": ("prices.xlsx", sheet(), "application/octet-stream")}).json()
    assert preview["errors"] == [] and [p["name"] for p in preview["plans"]] == ["Cloud-1", "Cloud-2"]

    r = submit(client)
    assert r.status_code == 201
    sid = r.json()["id"]
    assert r.json() == {"id": sid, "status": "pending", "email_sent": False}  # no smtp.json: straight to review

    listed = client.get("/admin/submissions", headers=ADMIN).json()["submissions"]
    assert [(s["id"], s["status"], s["provider_id"], s["provider_exists"]) for s in listed] == [
        (sid, "pending", "examplecloud", False)]
    d = client.get(f"/admin/submissions/{sid}", headers=ADMIN).json()
    assert d["diff"] == {"provider_id": "examplecloud", "exists": False, "read_automatically": False, "unchanged": 0,
                         "new": ["Cloud-1", "Cloud-2"], "removed": [], "changed": []}
    assert d["email_matches_website"] is True and d["terms"]["traffic_mode"] == "quota_download"

    r = client.post(f"/admin/submissions/{sid}/approve", headers=ADMIN, json={"provider_id": "examplecloud"})
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "approved", "provider_id": "examplecloud", "plans": 2,
                        "event": {"new": 2, "changed": 0, "removed": 0}, "published": []}
    assert sent[-1][0] == "sales@examplecloud.ir" and "منتشر شد" in sent[-1][1]

    # on the page: its name, its plan for the size, and where the prices come from
    table = json.loads((www / "prices.json").read_text(encoding="utf-8"))
    assert table["providers"]["examplecloud"]["name_fa"] == "ابر نمونه"
    size = next(s for s in table["sizes"] if (s["cpu"], s["ram_gb"], s["disk_gb"]) == (2, 4, 50))
    offer = next(o for o in size["offers"] if o["provider_id"] == "examplecloud")
    day = datetime.now(UTC).date().isoformat()
    assert (offer["plan"], offer["monthly_toman"], offer["cpu_shared"], offer["disk_type"]) == (
        "Cloud-2", "700000", False, "nvme")
    assert {"id": "submitted_by_provider", "date": day} in offer["conditions"]
    assert {"id": "ipv4_included"} in offer["conditions"]
    # and on the record of changes, as a provider that joined the page
    changes = json.loads((www / "changes.json").read_text(encoding="utf-8"))
    assert (changes["events"][0]["provider_id"], changes["events"][0]["source"]) == ("examplecloud", "added")
    assert changes["providers"]["examplecloud"]["name_en"] == "Example Cloud"
    saved = json.loads((state / "prices-state.json").read_text(encoding="utf-8"))
    assert saved["providers"]["examplecloud"]["source"] == "submission"
    assert saved["submitted_providers"]["examplecloud"]["policy"]["tax_rule"] == "examplecloud-vat"

    # decided once
    assert client.post(f"/admin/submissions/{sid}/approve", headers=ADMIN,
                       json={"provider_id": "examplecloud"}).status_code == 409


def test_a_price_change_from_a_provider_already_on_the_page_is_an_event_of_its_own(env):
    client, state, www, _ = env
    first = submit(client).json()["id"]
    client.post(f"/admin/submissions/{first}/approve", headers=ADMIN, json={"provider_id": "examplecloud"})
    again = submit(client, data=sheet([["Cloud-1", 1, 2, 25, "NVMe", 440000, 500, None, None],
                                       ["Cloud-3", 4, 8, 100, "NVMe", 1300000, 2000, None, None]])).json()["id"]
    d = client.get(f"/admin/submissions/{again}", headers=ADMIN).json()["diff"]
    assert (d["exists"], d["new"], d["removed"]) == (True, ["Cloud-3"], ["Cloud-2"])
    assert d["changed"] == [{"name": "Cloud-1", "old_toman": "400000", "new_toman": "440000", "percent": "10.0"}]
    r = client.post(f"/admin/submissions/{again}/approve", headers=ADMIN, json={"provider_id": "examplecloud"}).json()
    assert r["event"] == {"new": 1, "changed": 1, "removed": 1}
    event = json.loads((www / "changes.json").read_text(encoding="utf-8"))["events"][0]
    assert (event["provider_id"], event["source"]) == ("examplecloud", "provider")


def test_with_email_set_up_a_request_waits_for_its_link(env):
    client, state, _, sent = env
    (state / "smtp.json").write_text(json.dumps({"host": "smtp.example", "from": "Sarfeh <no-reply@example>"}))
    r = submit(client).json()
    assert (r["status"], r["email_sent"]) == ("unverified", True)
    link = re.search(r"https://\S+/api/verify\?token=(\S+)", sent[-1][2])
    assert link and sent[-1][0] == "sales@examplecloud.ir"
    bad = client.get("/verify?token=wrong", follow_redirects=False)
    assert bad.headers["location"] == "https://pendarsolutions.ir/sarfeh/submit/?verified=0"
    ok = client.get(f"/verify?token={link.group(1)}", follow_redirects=False)
    assert (ok.status_code, ok.headers["location"]) == (303, "https://pendarsolutions.ir/sarfeh/submit/?verified=1")
    assert client.get(f"/admin/submissions/{r['id']}", headers=ADMIN).json()["status"] == "pending"
    # a link works once
    again = client.get(f"/verify?token={link.group(1)}", follow_redirects=False)
    assert again.headers["location"].endswith("verified=0")


def test_rejecting_sends_the_note_and_changes_nothing_on_the_page(env):
    client, state, www, sent = env
    sid = submit(client).json()["id"]
    r = client.post(f"/admin/submissions/{sid}/reject", headers=ADMIN, json={"note": "Order links are missing."})
    assert r.json() == {"status": "rejected", "email_sent": True}
    assert "Order links are missing." in sent[-1][2]
    assert not (www / "prices.json").exists() and not (state / "prices-state.json").exists()


def test_bad_forms_and_files_are_refused_with_reasons(env):
    client, *_ = env
    r = submit(client, form={**FORM, "contact": {"name": "", "email": "nope"}})
    assert r.status_code == 422
    assert {e["field"] for e in r.json()["detail"]["errors"]} == {"contact.name", "contact.email"}
    r = submit(client, data=sheet([["Cloud-1", 1, 2, 25, None, 400000, None, None, None]]))  # quota with no traffic
    assert r.status_code == 422 and r.json()["detail"]["errors"][0]["column"] == "traffic_gb"
    r = client.post("/preview", files={"file": ("prices.xlsx", b"x" * (60 * 1024 + 1), "application/octet-stream")})
    assert r.status_code == 413


def test_admin_needs_the_secret_nginx_adds_and_a_post_from_the_site_itself(env):
    client, *_ = env
    sid = submit(client).json()["id"]
    assert client.get("/admin/submissions").status_code == 403
    assert client.get("/admin/submissions", headers={"X-Sarfeh-Admin": "guess"}).status_code == 403
    r = client.post(f"/admin/submissions/{sid}/approve", json={"provider_id": "examplecloud"},
                    headers={**ADMIN, "Origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.post(f"/admin/submissions/{sid}/approve", json={"provider_id": "Bad Id"}, headers=ADMIN)
    assert r.status_code == 400


def test_too_many_submissions_from_one_address_are_slowed_down(env):
    client, *_ = env
    codes = [submit(client).status_code for _ in range(7)]
    assert codes[:6] == [201] * 6 and codes[6] == 429


def test_the_owner_sees_each_providers_reads(env):
    client, state, www, sent = env
    health = {"schema": 1, "providers": {"serverir": {
        "last_ok": "2026-12-05T11:48:49+00:00", "run": "failed", "count": 21, "since": "2026-12-06T00:47:00+00:00",
        "last_error": "ParseError: product cards found but none had a price", "alerted_at": 17}}}
    (state / "read-health.json").write_text(json.dumps(health), encoding="utf-8")
    assert client.get("/admin/status").status_code == 403
    s = client.get("/admin/status", headers=ADMIN).json()
    reads = {r["id"]: r for r in s["reads"]}
    assert (reads["serverir"]["run"], reads["serverir"]["count"]) == ("failed", 21)
    assert reads["serverir"]["last_error"].startswith("ParseError")
    assert reads["liara"]["run"] is None and "arvancloud" in reads
    assert s["owner_alerts_configured"] is False
