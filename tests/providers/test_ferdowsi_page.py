"""Ferdowsi Cloud's ready cloud server plans, read from its plans API as the price reader got it on 2026-12-16."""

import gzip
import json
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from pricing_engine import Resource
from pricing_engine.models import LineStatus, PriceStatus
from pricing_engine.pricing import price_resource
from provider_adapters import FerdowsiAdapter, ParseError, RawCatalog, plan_sync

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "providers"
NOW = datetime(2026, 12, 16, tzinfo=UTC)
API = gzip.decompress((FIX / "ferdowsi-2026-12-16.json.gz").read_bytes()).decode("utf-8")


def rows(content=API):
    a = FerdowsiAdapter()
    return {i.sku: i for i in a.normalize_catalog(RawCatalog(a.provider_id, a.source_url, NOW, content))}


def changed(**plan_fields):
    """The API with its first plan changed."""
    data = json.loads(API)
    data["data"]["plans"][0].update(plan_fields)
    return json.dumps(data)


def test_the_four_plans_are_read_from_rial():
    # the page shows the API's numbers divided by ten as Toman: CI-1 "1,750 تومان/ ساعتی"
    by = rows()
    assert {s: i.price_toman for s, i in by.items()} == {
        "CI-1": D(1260000), "CI-2": D(2286000), "CI-5": D(3312000), "CI-6": D(4338000)}
    ci1 = by["CI-1"]
    assert (ci1.cpu_cores, ci1.ram_gb, ci1.storage_gb) == (D(2), D(4), D(25))
    assert ci1.attributes["hourly_price_toman"] == "1750" and ci1.attributes["hours_per_month"] == 720
    assert ci1.datacenter == "Ferdowsi University (Mashhad)"
    assert ci1.source_url == "https://ferdowsi.cloud/fa/services-price"


def test_one_ip_and_fair_use_traffic_without_a_limit():
    ci1 = rows()["CI-1"]
    assert ci1.attributes["ipv4_included"] == 1
    assert ci1.attributes["traffic_policy"] == "fair_use"
    assert "fair_use_download_gb_per_day" not in ci1.attributes and ci1.included_traffic_gb is None


def test_unstated_terms_stay_unknown():
    ci1 = rows()["CI-1"]
    # the API says hdd and the cloud server page says NVMe, so neither is used; VAT and CPU class aren't stated
    assert ci1.tax_included is None and ci1.cpu_shared is None and ci1.storage_type is None
    assert "disk_class" not in ci1.attributes and "generation" not in ci1.attributes


def test_a_quote_includes_the_traffic_and_says_the_limit_is_unstated(snapshot):
    r = Resource(id="web", service_type="compute_vm", provider_id="ferdowsi", sku="CI-1", requires_public_ipv4=True,
                 expected_monthly_download_gb=D(500), expected_monthly_upload_gb=D(50))
    priced = price_resource(r, snapshot)
    assert priced.status == PriceStatus.EXACT and priced.monthly_total_toman == D(1260000)
    traffic = next(c for c in priced.components if c.code == "traffic")
    assert traffic.status == LineStatus.INCLUDED and traffic.subtotal_toman == 0
    assert traffic.note == "no fair-use limit stated"
    assert any("no limit is stated" in a for a in priced.assumptions)
    ip = next(c for c in priced.components if c.code == "ipv4")
    assert ip.subtotal_toman == 0  # one IP comes with the plan


def test_live_equals_the_seed(snapshot):
    a = FerdowsiAdapter()
    plan = plan_sync(a, RawCatalog(a.provider_id, a.source_url, NOW, API), snapshot.provider_items("ferdowsi"))
    assert plan.status == "ok" and plan.changes == []


@pytest.mark.parametrize(("fields", "match"), [
    ({"ratings": {"monthly": 13140000.0, "daily": 420000.0, "hourly": 17500.0}}, "720 hours"),
    ({"bandwidth": {"size": 1000, "unit": "GB"}}, "no longer unlimited"),
    ({"percent": 20}, "discount"),
    ({"is_vip": True}, "VIP"),
    ({"ram": {"size": 4, "unit": "TB"}}, "RAM in an unknown unit"),
    ({"flavor_type": "VPS"}, "not a mhd-fum1 cloud server"),
    ({"ratings": {"monthly": 0, "daily": 0, "hourly": 0}}, "must be positive"),
])
def test_a_plan_it_cannot_understand_fails_the_read(fields, match):
    with pytest.raises(ParseError, match=match):
        rows(changed(**fields))


@pytest.mark.parametrize("content", ["<html>maintenance</html>", '{"data": {"plans": []}}', '{"data": []}'])
def test_a_reply_without_plans_fails_the_read(content):
    with pytest.raises(ParseError):
        rows(content)
