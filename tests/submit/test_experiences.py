"""A customer's experience of a provider: written on the price page, read by the owner, and only then shown."""

import json

import pytest
from fastapi.testclient import TestClient

from finops_submit import notify
from finops_submit.app import Settings, create_app
from finops_submit.textcheck import flags, flatten

SECRET = "s3cret-from-nginx"
ADMIN = {"X-Sarfeh-Admin": SECRET}
GOOD = {"provider_id": "liara", "name": "بهنام", "service": "server_medium", "tenure": "over_a_year",
        "stability": 4, "support": 2, "billing": 5,
        "text": "دو بار قطعی داشتیم و هر دو بار خودشان زودتر خبر دادند. تیکت‌ها دیر جواب می‌گیرند."}


@pytest.fixture
def env(tmp_path, monkeypatch):
    state, www = tmp_path / "state", tmp_path / "www"
    state.mkdir()
    www.mkdir()
    (state / "admin-secret").write_text(SECRET + "\n")
    told = []
    monkeypatch.setattr(notify, "notify_owner", lambda d, text, button=None: told.append((text, button)) or True)
    client = TestClient(create_app(Settings(state, www, "https://pendarsolutions.ir/sarfeh")))
    return client, state, www, told


def write(client, address="203.0.113.7", **changes):
    return client.post("/experiences", json={**GOOD, **changes}, headers={"X-Forwarded-For": address})


def shown(www):
    return json.loads((www / "experiences.json").read_text(encoding="utf-8"))


def test_an_experience_is_shown_only_after_the_owner_approves_it(env):
    client, state, www, told = env
    assert shown(www)["providers"] == {}  # the page's file is there from the first day, empty

    r = write(client)
    assert r.status_code == 201 and r.json() == {"status": "pending"}
    assert shown(www)["providers"] == {}
    text, button = told[0]
    assert "لیارا" in text and "بهنام" in text and "چیزی پیدا نشد" in text
    waiting = client.get("/admin/experiences", headers=ADMIN).json()["experiences"]
    assert [(e["status"], e["provider_id"], e["flags"], e["same_address"]) for e in waiting] == [("pending", "liara", [], 0)]
    eid = waiting[0]["id"]
    assert button == ("خواندن و تصمیم", f"https://pendarsolutions.ir/sarfeh/admin/?experience={eid}")
    assert "address_hash" not in waiting[0]

    assert client.post(f"/admin/experiences/{eid}/approve", headers=ADMIN).json() == {"status": "approved"}
    liara = shown(www)["providers"]["liara"]
    assert liara["count"] == 1 and liara["average"] is None  # one experience is not an average
    assert liara["items"][0] == {
        "id": eid, "name": "بهنام", "written_on": waiting[0]["created_at"][:10], "service": "server_medium",
        "tenure": "over_a_year", "stability": 4, "support": 2, "billing": 5, "text": GOOD["text"], "reply": None}

    # the provider's answer goes under it, and can be taken away again
    r = client.put(f"/admin/experiences/{eid}/reply", headers=ADMIN, json={"text": " از مهر پشتیبانی شبانه هم داریم. "})
    assert r.json() == {"reply": "از مهر پشتیبانی شبانه هم داریم."}
    assert shown(www)["providers"]["liara"]["items"][0]["reply"]["text"] == "از مهر پشتیبانی شبانه هم داریم."
    client.put(f"/admin/experiences/{eid}/reply", headers=ADMIN, json={"text": ""})
    assert shown(www)["providers"]["liara"]["items"][0]["reply"] is None

    # taken off the page, it is gone from the file, and it cannot be approved back by accident
    assert client.post(f"/admin/experiences/{eid}/remove", headers=ADMIN).json() == {"status": "removed"}
    assert shown(www)["providers"] == {}
    assert client.post(f"/admin/experiences/{eid}/approve", headers=ADMIN).status_code == 409
    assert client.put(f"/admin/experiences/{eid}/reply", headers=ADMIN, json={"text": "x"}).status_code == 409


def test_a_provider_answers_from_the_page_and_the_owner_decides(env):
    client, _, www, told = env
    write(client)
    eid = client.get("/admin/experiences", headers=ADMIN).json()["experiences"][0]["id"]
    answer = {"name": "سارا، پشتیبانی لیارا", "email": "Support@liara.ir", "text": "از مهر پشتیبانی شبانه هم داریم."}
    # nothing to answer until the experience is on the page
    assert client.post(f"/experiences/{eid}/reply", json=answer).status_code == 404
    client.post(f"/admin/experiences/{eid}/approve", headers=ADMIN)

    r = client.post(f"/experiences/{eid}/reply", json={"name": "س", "email": "not-an-email", "text": "کوتاه"})
    assert [e["field"] for e in r.json()["detail"]["errors"]] == ["name", "email", "text"]
    assert client.post(f"/experiences/{eid}/reply", json={**answer, "website": "x"}).json() == {"status": "pending"}
    assert client.get("/admin/experiences", headers=ADMIN).json()["experiences"][0]["reply_waiting"] is None

    assert client.post(f"/experiences/{eid}/reply", json=answer).status_code == 201
    assert shown(www)["providers"]["liara"]["items"][0]["reply"] is None  # waits, like the experience did
    waiting = client.get("/admin/experiences", headers=ADMIN).json()["experiences"][0]["reply_waiting"]
    assert (waiting["email"], waiting["email_at_website"], waiting["flags"]) == ("support@liara.ir", True, [])
    assert "ایمیل از دامنه‌ی خود ارائه‌دهنده است" in told[-1][0] and "support@liara.ir" in told[-1][0]

    # an answer from somewhere else says so, and takes the place of the one that waited
    client.post(f"/experiences/{eid}/reply", json={**answer, "email": "someone@gmail.com"})
    waiting = client.get("/admin/experiences", headers=ADMIN).json()["experiences"][0]["reply_waiting"]
    assert waiting["email_at_website"] is False and "دامنه‌ی ارائه‌دهنده نیست" in told[-1][0]
    assert client.post(f"/admin/experiences/{eid}/reply/discard", headers=ADMIN).json() == {"reply": None}
    assert client.post(f"/admin/experiences/{eid}/reply/publish", headers=ADMIN).status_code == 409

    client.post(f"/experiences/{eid}/reply", json=answer)
    assert client.post(f"/admin/experiences/{eid}/reply/publish", headers=ADMIN).json() == {"reply": answer["text"]}
    item = shown(www)["providers"]["liara"]["items"][0]
    assert item["reply"]["text"] == answer["text"] and "email" not in json.dumps(item)
    assert client.get("/admin/experiences", headers=ADMIN).json()["experiences"][0]["reply_waiting"] is None
    assert client.post(f"/admin/experiences/{eid}/reply/publish").status_code == 403


def test_averages_wait_for_three_experiences_and_round_halves_up(env):
    client, _, www, _ = env
    for i, marks in enumerate([(5, 1, 4), (4, 2, 4), (4, 1, 3)]):
        write(client, address=f"203.0.113.{i}", stability=marks[0], support=marks[1], billing=marks[2])
    for e in client.get("/admin/experiences", headers=ADMIN).json()["experiences"][:2]:
        client.post(f"/admin/experiences/{e['id']}/approve", headers=ADMIN)
    assert shown(www)["providers"]["liara"]["average"] is None
    last = client.get("/admin/experiences", headers=ADMIN).json()["experiences"][2]
    client.post(f"/admin/experiences/{last['id']}/approve", headers=ADMIN)
    liara = shown(www)["providers"]["liara"]
    assert liara["count"] == 3
    assert liara["average"] == {"stability": "4.3", "support": "1.3", "billing": "3.7"}


def test_a_turned_down_experience_never_reaches_the_page_but_can_be_approved_later(env):
    client, _, www, _ = env
    write(client)
    eid = client.get("/admin/experiences", headers=ADMIN).json()["experiences"][0]["id"]
    assert client.post(f"/admin/experiences/{eid}/reject", headers=ADMIN).json() == {"status": "rejected"}
    assert shown(www)["providers"] == {}
    assert client.post(f"/admin/experiences/{eid}/reject", headers=ADMIN).status_code == 409
    assert client.post(f"/admin/experiences/{eid}/approve", headers=ADMIN).status_code == 200
    assert shown(www)["providers"]["liara"]["count"] == 1
    assert client.post("/admin/experiences/nothing/approve", headers=ADMIN).status_code == 404
    assert client.post(f"/admin/experiences/{eid}/publish", headers=ADMIN).status_code == 404


def test_what_is_wrong_with_a_form_is_said_field_by_field(env):
    client, _, _, _ = env
    r = write(client, provider_id="nosuchcloud", name="ب", text="کوتاه", service="mainframe", tenure="forever",
              stability=6, support=True, billing="5")
    assert r.status_code == 422
    assert [e["field"] for e in r.json()["detail"]["errors"]] == [
        "provider_id", "name", "text", "service", "tenure", "stability", "support", "billing"]
    assert write(client, text="خ" * 401).json()["detail"]["errors"][0]["field"] == "text"
    r = client.post("/experiences", content=b"not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert client.get("/admin/experiences", headers=ADMIN).json()["experiences"] == []


def test_one_address_writes_about_a_provider_once_and_the_owner_sees_shared_addresses(env):
    client, _, _, _ = env
    assert write(client).status_code == 201
    assert write(client, name="کس دیگر").status_code == 409
    assert write(client, provider_id="arvancloud").status_code == 201  # another provider is another experience
    assert write(client, address="198.51.100.9").status_code == 201
    listed = client.get("/admin/experiences", headers=ADMIN).json()["experiences"]
    assert sorted(e["same_address"] for e in listed) == [0, 1, 1]
    # turned down, the same address may write again
    first = next(e for e in listed if e["provider_id"] == "liara" and e["same_address"] == 1)
    client.post(f"/admin/experiences/{first['id']}/reject", headers=ADMIN)
    assert write(client).status_code == 201


def test_robots_other_sites_and_floods_are_kept_out(env):
    client, state, _, told = env
    # the field no person sees: answered like any other, kept nowhere
    r = client.post("/experiences", json={**GOOD, "website": "https://spam.example"})
    assert r.status_code == 201 and r.json() == {"status": "pending"}
    assert client.get("/admin/experiences", headers=ADMIN).json()["experiences"] == [] and told == []
    # a form posted from another site
    assert client.post("/experiences", json=GOOD, headers={"Origin": "https://elsewhere.example"}).status_code == 403
    assert client.post("/experiences", json=GOOD, headers={"Origin": "https://pendarsolutions.ir",
                                                           "X-Forwarded-For": "192.0.2.1"}).status_code == 201
    # five an hour from one address
    codes = [write(client, address="192.0.2.50", provider_id="nosuchcloud").status_code for _ in range(6)]
    assert codes == [422] * 5 + [429]
    # the owner's part without nginx's header
    assert client.get("/admin/experiences").status_code == 403
    assert client.post("/admin/experiences/x/approve").status_code == 403
    assert client.put("/admin/experiences/x/reply", json={"text": "x"}).status_code == 403
    assert client.put("/admin/experiences/x/reply", json={"text": "x"},
                      headers={**ADMIN, "Origin": "https://elsewhere.example"}).status_code == 403
    # no address is kept as written
    assert b"192.0.2.1" not in (state / "experiences.db").read_bytes()


def test_the_filter_tells_the_owner_where_to_look(env):
    client, state, _, told = env
    write(client, text="این شرکت کلاه بردااااره!! بیاین t.me/arzan_server یا 0912 345 6789")
    e = client.get("/admin/experiences", headers=ADMIN).json()["experiences"][0]
    assert e["flags"] == ["accusation", "link", "contact"] and e["status"] == "pending"
    assert "فیلتر: اتهام، لینک، راه تماس" in told[0][0]


@pytest.mark.parametrize(("text", "expected"), [
    ("تست دیسک را با چه ابزاری گرفتید؟ پشتیبانی خوب بود و هیچ کس بدقولی نکرد.", []),
    ("بعد زد و سرور بالا آمد، خرید دوم هم خوب بود. اشغال دیسک کم است.", []),
    ("kheili mozakhrafe, hamashoon dozdan", ["word", "accusation"]),
    ("خيلي مـزخـ\u200cـرف بود، ا.ح.م.ق\u200cها", ["word"]),
    ("ا ح م ق هستند", ["word"]),
    ("بی\u200cشعورها جواب تیکت نمی\u200cدهند", ["word"]),
    ("کلاهبرداری محض است", ["accusation"]),
    ("دزدی می\u200cکنند", ["accusation"]),
    ("these guys are scammers", ["accusation"]),
    ("قیمت‌ها در example.ir/prices هست", ["link"]),
    ("به من پیام بدهید @some_seller", ["contact"]),
    ("ایمیل بزنید a.b@example.com", ["link", "contact"]),
    ("شماره‌ام ۰۹۱۲۳۴۵۶۷۸۹", ["contact"]),
    ("۴ هسته و ۸ گیگ رم، ۱۴ ماه، ماهی ۸۹۷۰۰۰ تومان", []),
])
def test_the_filter_reads_through_spacing_spelling_and_latin_letters(text, expected):
    assert flags(text) == expected


def test_the_owner_adds_words_without_a_release(tmp_path):
    assert flags("واقعاً افتضاح بود") == []
    (tmp_path / "experience-words.txt").write_text("# my own\nافتضاح\n", encoding="utf-8")
    assert flags("واقعاً افتـــضاح بود", state_dir=tmp_path) == ["word"]
    assert flatten("بيييشعوووور") == "بیشعور"
