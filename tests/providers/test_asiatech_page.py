"""Asiatech's VPS plans on cloud.ir's tariff page, read from the page as the price reader got it on 2026-12-16."""

import gzip
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from provider_adapters import AsiatechAdapter, ParseError, RawCatalog, plan_sync

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "providers"
NOW = datetime(2026, 12, 16, tzinfo=UTC)
PAGE = gzip.decompress((FIX / "asiatech-2026-12-16.html.gz").read_bytes()).decode("utf-8")


def rows(content=PAGE):
    a = AsiatechAdapter()
    return {i.sku: i for i in a.normalize_catalog(RawCatalog(a.provider_id, a.source_url, NOW, content))}


def test_the_six_vps_plans_are_read_from_rial():
    by = rows()
    assert {s: i.price_toman for s, i in by.items()} == {
        "AT-VPS-B1": D(695950), "AT-VPS-B2": D(1160950), "AT-VPS-G1": D(1517450), "AT-VPS-G2": D(2788450),
        "AT-VPS-A1": D(6353450), "AT-VPS-A2": D(10677950)}
    b2 = by["AT-VPS-B2"]
    assert (b2.cpu_cores, b2.ram_gb, b2.storage_gb, b2.included_traffic_gb) == (D(2), D(4), D(40), D(150))
    assert b2.attributes["price_rial_stated"] == "11609500" and b2.datacenter == "Asiatech"
    assert b2.attributes["ip_free_count"] == 1 and "IPv6" in b2.attributes["features_fa"]


def test_the_cloud_packages_and_odd_plans_are_left_out():
    # their traffic charge has no unit and their IP's cost isn't stated; MikroTik, enterprise and demo aren't servers
    by = rows()
    assert not [s for s in by if not s.startswith("AT-VPS-")]


def test_vat_is_stated_as_added_but_no_rate_and_the_rest_unknown():
    b1 = rows()["AT-VPS-B1"]
    assert b1.tax_included is False and b1.attributes["vat_added_rate_not_stated"] is True
    assert b1.cpu_shared is None and b1.storage_type is None and b1.traffic_direction is None
    assert "overage_toman_per_gb" not in b1.attributes and "ipv4_included" not in b1.attributes


def test_live_equals_the_seed(snapshot):
    a = AsiatechAdapter()
    plan = plan_sync(a, RawCatalog(a.provider_id, a.source_url, NOW, PAGE), snapshot.provider_items("asiatech"))
    assert plan.status == "ok" and plan.changes == []


@pytest.mark.parametrize(("old", "new", "match"), [
    ("۶,۹۵۹,۵۰۰ ریال", "۶,۹۵۹,۵۰۰ تومان", "monthly price"),
    ("150GB", "150TB", "ترافیک پایه"),
    ("IP رایگان", "IP اضافه", "ip_free"),
    ("AT-VPS-", "XX-VPS-", "no AT-VPS plan boxes"),
])
def test_a_box_it_cannot_understand_fails_the_read(old, new, match):
    assert old in PAGE
    with pytest.raises(ParseError, match=match):
        rows(PAGE.replace(old, new))
