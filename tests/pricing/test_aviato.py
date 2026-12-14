"""Aviato's plans: a quota of traffic entering the server, free traffic leaving it, a published overage rate."""

from decimal import Decimal as D

from pricing_engine import Resource
from pricing_engine.models import BillingContext, LineStatus, PriceStatus
from pricing_engine.pricing import price_resource


def starter(download: str, upload: str, quantity: int = 1, ipv4: bool = False) -> Resource:
    return Resource(id="r", service_type="compute_vm", provider_id="aviato", sku="Starter", quantity=quantity,
                    expected_monthly_download_gb=D(download), expected_monthly_upload_gb=D(upload),
                    requires_public_ipv4=ipv4)


def test_the_seed_holds_the_four_plans(snapshot):
    rows = [i for i in snapshot.items if i.provider_id == "aviato"]
    assert [r.sku for r in rows] == ["Starter", "Growth", "Scale", "Enterprise"]
    assert all(r.attributes["overage_toman_per_gb"] == "900" for r in rows)


def test_traffic_leaving_the_server_is_free(snapshot):
    p = price_resource(starter(download="5000", upload="40"), snapshot)
    assert p.status == PriceStatus.EXACT
    assert p.monthly_total_toman == D(960000)
    traffic = next(c for c in p.components if c.code == "traffic")
    assert traffic.status == LineStatus.INCLUDED and traffic.quantity == 40


def test_traffic_entering_beyond_the_quota_is_priced_at_the_published_rate(snapshot):
    # 300 GiB included in Starter: 350 in is 50 over, at 900 Toman each (Aviato's own example: 45,000 Toman)
    p = price_resource(starter(download="0", upload="350"), snapshot)
    assert p.status == PriceStatus.EXACT
    over = next(c for c in p.components if c.code == "traffic.overage")
    assert (over.quantity, over.unit_price_toman, over.subtotal_toman) == (50, 900, 45000)
    assert p.monthly_total_toman == D(960000) + D(45000)


def test_the_stated_address_is_included_at_no_cost(snapshot):
    p = price_resource(starter(download="0", upload="0", ipv4=True), snapshot)
    ip = next(c for c in p.components if c.code == "ipv4")
    assert (ip.status, ip.subtotal_toman) == (LineStatus.INCLUDED, 0)


def test_no_tax_line_since_vat_is_charged_only_if_the_customer_asks(snapshot):
    p = price_resource(starter(download="0", upload="0"), snapshot, BillingContext(include_tax=True))
    assert p.tax_lines == []
