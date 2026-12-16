"""Mahan Cloud's Iran VPS price table, read from the page as the price reader got it on 2026-12-16."""

import gzip
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from provider_adapters import MahanCloudAdapter, ParseError, RawCatalog, plan_sync

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "providers"
NOW = datetime(2026, 12, 16, tzinfo=UTC)
PAGE = gzip.decompress((FIX / "mahancloud-2026-12-16.html.gz").read_bytes()).decode("utf-8")


def rows(content=PAGE):
    a = MahanCloudAdapter()
    return {i.sku: i for i in a.normalize_catalog(RawCatalog(a.provider_id, a.source_url, NOW, content))}


def test_every_plan_in_the_table_is_read():
    by = rows()
    assert {s: i.price_toman for s, i in by.items()} == {
        "SSD20-2-2-100": D(622000), "SSD25-2-2-100": D(697500), "SSD35-2-2-150": D(799000),
        "SSD40-4-2-200": D(897000), "SSD50-2-2-150": D(997500), "SSD70-4-2-200": D(997000),
        "SSD60-8-4-200": D(1398000), "SSD90-8-4-250": D(1598400), "SSD100-12-8-300": D(2899000),
        "SSD200-24-8-500": D(4999000), "GOLD": D(3699000)}
    gold = by["GOLD"]
    assert (gold.cpu_cores, gold.ram_gb, gold.storage_gb, gold.included_traffic_gb) == (D(8), D(16), D(170), D(750))
    assert gold.attributes["disk_class"] == "ssd" and gold.attributes["traffic_policy"] == "included_quota"


def test_the_two_core_plan_is_the_tables_622000_not_the_homepage_slider_662000():
    # the homepage's desktop slider said 662,000 on 2026-12-16; the table's 3- and 6-month prices agree with 622,000
    small = rows()["SSD20-2-2-100"]
    assert small.price_toman == D(622000)
    assert small.attributes["term_prices_toman"] == {"month": "622000", "3month": "1837000", "6month": "3635000"}
    assert D(small.attributes["term_prices_toman"]["3month"]) == 3 * small.price_toman - 29000


def test_unstated_terms_stay_unknown():
    small = rows()["SSD20-2-2-100"]
    assert small.tax_included is None and small.cpu_shared is None and small.datacenter is None
    assert small.traffic_direction is None and "overage_toman_per_gb" not in small.attributes
    assert "ipv4_included" not in small.attributes and small.attributes["fixed_ip_stated"] is True


def test_live_equals_the_seed(snapshot):
    a = MahanCloudAdapter()
    plan = plan_sync(a, RawCatalog(a.provider_id, a.source_url, NOW, PAGE), snapshot.provider_items("mahancloud"))
    assert plan.status == "ok" and plan.changes == []


@pytest.mark.parametrize(("old", "new", "match"), [
    ("قیمت 6 ماهه", "قیمت 12 ماهه", "unknown column"),
    ("622,000 تومان", "622,000 ریال", "month price"),
    ("2Core</td>", "2vCPU</td>", "CPU"),
    ("نام بسته", "پلن", "no price table"),
])
def test_a_table_it_cannot_understand_fails_the_read(old, new, match):
    assert old in PAGE
    with pytest.raises(ParseError, match=match):
        rows(PAGE.replace(old, new))
