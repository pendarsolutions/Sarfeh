"""Aviato's plans API, read from a copy saved on 2026-12-12 (tests never reach live sites)."""

import gzip
import json
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from provider_adapters import AviatoAdapter, ParseError, RawCatalog, plan_sync

FIXTURES = Path(__file__).parents[1] / "fixtures" / "providers"
AT = datetime(2026, 12, 12, 10, 34, tzinfo=UTC)


def api() -> dict:
    return json.loads(gzip.open(FIXTURES / "aviato-2026-12-12.json.gz", "rt", encoding="utf-8").read())


def raw(data: dict | str) -> RawCatalog:
    content = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return RawCatalog("aviato", AviatoAdapter.source_url, AT, content, content_type="application/json")


def test_the_four_server_plans_in_toman():
    items = AviatoAdapter().normalize_catalog(raw(api()))
    by = {i.sku: i for i in items}
    assert list(by) == ["Starter", "Growth", "Scale", "Enterprise"]
    s = by["Starter"]
    # 9,600,000 Rial in the API is the 960,000 Toman on aviato.ir/pricing
    assert (s.cpu_cores, s.ram_gb, s.storage_gb, s.included_traffic_gb, s.price_toman) == (2, 4, 30, 300, D(960000))
    assert (by["Enterprise"].included_traffic_gb, by["Enterprise"].price_toman) == (1024, D(5928000))
    assert {(i.product_family, i.billing_period, i.tax_included, i.source_price_date) for i in items} == {
        ("general_purpose", "month", False, "2026-12-12")}


def test_the_router_image_is_not_a_server():
    assert any(p["slug"] == "routeros" for p in api()["data"])
    assert "RouterOS" not in {i.sku for i in AviatoAdapter().normalize_catalog(raw(api()))}


def test_the_terms_aviato_stated_in_writing_are_on_every_row():
    # not in the API: Aviato stated them to Pendar on 2026-12-14, for all its plans
    items = AviatoAdapter().normalize_catalog(raw(api()))
    assert {(i.datacenter, i.cpu_shared) for i in items} == {("Aviato (Kerman)", True)}
    # the disk differs between host servers (SAS SSD or NVMe), so the row's storage type, part of its identity,
    # stays unset and the class is said apart
    assert {(i.storage_type, i.attributes["disk_class"], i.attributes["disk_raid"]) for i in items} == {
        (None, "ssd_or_nvme", True)}
    # VAT is 10% but isn't charged to individual accounts unless asked: never added to the price, said beside it
    assert {(i.tax_included, i.attributes["vat_percent_on_request"]) for i in items} == {(False, 10)}
    assert {i.attributes["terms_stated_on"] for i in items} == {"2026-12-14"}
    assert items[0].attributes["terms_stated_topics"] == ["ip", "cpu", "disk", "datacenter", "tax"]


def test_traffic_is_an_inbound_quota_with_a_published_overage_rate():
    items = AviatoAdapter().normalize_catalog(raw(api()))
    assert {i.attributes["traffic_policy"] for i in items} == {"included_quota"}
    assert {i.attributes["overage_toman_per_gb"] for i in items} == {"900"}
    assert {i.attributes["traffic_unit"] for i in items} == {"GiB"}


def test_one_address_per_plan_and_the_hourly_and_stopped_prices_kept_aside():
    s = AviatoAdapter().normalize_catalog(raw(api()))[0]
    assert s.attributes["ipv4_included"] == 1
    # billing is hourly, but the monthly price is what is compared; the hourly field stays empty so the engine
    # never prices Aviato by the hour
    assert s.hourly_price_toman is None and s.attributes["hourly_price_toman"] == "1315.0684932"
    assert s.attributes["stopped_monthly_toman"] == "240000"


def test_the_catalog_holds_what_the_api_says(snapshot):
    plan = plan_sync(AviatoAdapter(), raw(api()), snapshot.provider_items("aviato"))
    assert plan.status == "ok" and plan.changes == []


def _plan(d: dict, i: int = 0) -> dict:
    return d["data"][i]


@pytest.mark.parametrize(("change", "message"), [
    (lambda d: d["meta"].update(currency="IRT"), "not in Rial"),
    (lambda d: _plan(d)["network"].update(direction="both"), "traffic terms changed"),
    (lambda d: _plan(d)["network"].update(direction="egress"), "traffic terms changed"),
    (lambda d: _plan(d)["network"].update(price_unit_bytes=1000**3), "no longer priced per GiB"),
    (lambda d: _plan(d).update(network=None), "no traffic terms"),
    (lambda d: _plan(d).update(monthly_price=None), "monthly price is not a number"),
    (lambda d: _plan(d).update(monthly_price=0), "monthly price must be positive"),
    (lambda d: _plan(d).update(cpu_cores=True), "vCPU is not a number"),
    (lambda d: _plan(d).update(ip_count="1"), "IP count is not a whole number"),
    (lambda d: _plan(d).update(name=""), "without a name"),
    (lambda d: d.update(data=[p for p in d["data"] if p["slug"] == "routeros"]), "lists no plans"),
    (lambda d: d.pop("data"), "unknown shape"),
])
def test_a_changed_api_fails_rather_than_guesses(change, message):
    data = api()
    change(data)
    with pytest.raises(ParseError, match=message):
        AviatoAdapter().normalize_catalog(raw(data))
    assert plan_sync(AviatoAdapter(), raw(data), []).status == "failed"


def test_an_error_page_is_not_json():
    with pytest.raises(ParseError, match="didn't return JSON"):
        AviatoAdapter().normalize_catalog(raw("<html>503</html>"))
