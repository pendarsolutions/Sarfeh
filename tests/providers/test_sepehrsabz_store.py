"""Sepehr Sabz's VPS plans, read from its store's pages and order forms as the price reader got them on 2026-12-21."""

import gzip
import json
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from provider_adapters import ParseError, RawCatalog, SepehrSabzAdapter, plan_sync
from provider_adapters.sepehrsabz import order_fields

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "providers"
NOW = datetime(2026, 12, 21, tzinfo=UTC)
SAVED = gzip.decompress((FIX / "sepehrsabz-2026-12-21.json.gz").read_bytes()).decode("utf-8")


def rows(content=SAVED):
    a = SepehrSabzAdapter()
    return {i.sku: i for i in a.normalize_catalog(RawCatalog(a.provider_id, a.source_url, NOW, content))}


def changed(part, family, old, new):
    """The saved read with one piece of text changed in a family's store page, order form or summary."""
    packed = json.loads(SAVED)
    holder = packed["pages"] if part == "page" else packed["orders"][family]
    key = family if part == "page" else part
    assert old in holder[key]
    holder[key] = holder[key].replace(old, new)
    return json.dumps(packed, ensure_ascii=False)


def test_six_plans_on_each_of_three_uplinks_read_from_rial():
    by = rows()
    assert len(by) == 18
    assert {s: i.price_toman for s, i in by.items() if s.startswith("vps-tic/")} == {
        "vps-tic/start": D(632500), "vps-tic/eco": D(828000), "vps-tic/jump": D(977500),
        "vps-tic/expert": D(1092500), "vps-tic/max": D(1552500), "vps-tic/turb": D(2415000)}
    jump = by["vps-asiatech/jump"]
    assert (jump.name, jump.cpu_cores, jump.ram_gb, jump.storage_gb, jump.included_traffic_gb) == (
        "پرش", D(2), D(4), D(10), D(50))
    assert (jump.product_family, jump.billing_period, jump.unit) == ("vps_asiatech", "30_days", "plan_30_days")
    assert jump.attributes["uplink"] == "Asiatech" and "cluster" not in jump.attributes
    assert jump.source_url == "https://server.sepehrsabz.ir/store/vps-asiatech"
    # the same plan costs the same on every uplink; the Respina «توربو» is written with 10 GB of disk, the others 20
    assert {by[f"vps-{u}/jump"].price_toman for u in ("tic", "asiatech", "respina")} == {D(977500)}
    assert (by["vps-tic/turb"].storage_gb, by["vps-respina/turbo"].storage_gb) == (D(20), D(10))


def test_the_order_form_gives_the_price_of_extra_disk_the_vat_and_the_ip():
    jump = rows()["vps-tic/jump"]
    # 10 GB of extra disk was 500,000 Rial in the form's summary: 5,000 Toman a GB; its slider goes to 500
    assert jump.attributes["extra_disk_toman_per_gb"] == "5000" and jump.attributes["extra_disk_max_gb"] == 500
    assert jump.attributes["ipv4_included"] == 1 and jump.tax_included is False
    assert jump.attributes["traffic_policy"] == "included_quota" and jump.attributes["disk_class"] == "ssd"


def test_what_sepehr_sabz_stated_in_writing_is_marked_as_its_word():
    jump = rows()["vps-tic/jump"]
    assert jump.cpu_shared is True
    assert jump.attributes["terms_stated_on"] == "2026-12-21"
    assert jump.attributes["terms_stated_topics"] == ["traffic", "ip", "cpu", "tax"]
    # a price for a terabyte is not a rate per GB: kept, never applied
    assert jump.attributes["extra_traffic_toman_per_tb"] == "910000" and "overage_toman_per_gb" not in jump.attributes
    assert jump.traffic_direction is None and jump.datacenter is None


def test_the_form_is_posted_as_the_page_posts_it():
    form = json.loads(SAVED)["orders"]["vps-tic"]["form"]
    fields = order_fields(form, 10)
    assert fields["a"] == "confproduct" and fields["calctotal"] == "true" and fields["billingcycle"] == "monthly"
    assert fields["configoption[18]"] == "10" and fields["configoption[17]"] == "64"  # extra disk; IPv4 only
    assert "rootpw" not in fields


def test_live_equals_the_seed(snapshot):
    a = SepehrSabzAdapter()
    plan = plan_sync(a, RawCatalog(a.provider_id, a.source_url, NOW, SAVED), snapshot.provider_items("sepehrsabz"))
    assert plan.status == "ok" and plan.changes == []


@pytest.mark.parametrize(("part", "old", "new", "match"), [
    ("page", "6,325,000 ریال", "6,325,000 تومان", "price"),
    ("page", "ماهانه", "سالانه", "price"),
    ("page", "<cpu>CPU</cpu>", "<cpu>vCPU</cpu>", "unknown feature"),
    ("page", "1 Core", "1 vCPU", "CPU"),
    ("page", "30روز", "31روز", "service period"),
    ("page", 'class="product clearfix"', 'class="plan"', "no plan cards"),
    ("summary", "@ 10.00%", "@ 9.00%", "VAT"),
    ("summary", "فضای دیسک اضافه: 10", "فضای دیسک اضافه: 15", "extra disk"),
    ("summary", "500,000 ریال", "500,005 ریال", "price per GB"),
    ("summary", "6,325,000 ریال", "6,300,000 ریال", "not the plan card's"),
    ("summary", "کانفیگ IP: IPv4", "کانفیگ IP: IPv6", "IPv4"),
    ("form", "max: 500,", "max: unlimited,", "slider"),
])
def test_a_store_it_cannot_understand_fails_the_read(part, old, new, match):
    with pytest.raises(ParseError, match=match):
        rows(changed(part, "vps-tic", old, new))


def test_a_family_without_its_order_summary_has_no_price_for_extra_disk():
    packed = json.loads(SAVED)
    del packed["orders"]["vps-respina"]
    with pytest.raises(ParseError, match="extra disk has no price"):
        rows(json.dumps(packed, ensure_ascii=False))
