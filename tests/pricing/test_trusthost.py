"""TrustHost's plans: a quota of traffic entering the server, free traffic leaving it, a published overage rate."""

from decimal import Decimal as D

from pricing_engine import Resource
from pricing_engine.models import BillingContext, LineStatus, PriceStatus
from pricing_engine.pricing import price_resource


def jaraghe(download: str, upload: str, quantity: int = 1, ipv4: bool = False) -> Resource:
    return Resource(id="r", service_type="compute_vm", provider_id="trusthost", sku="جرقه", quantity=quantity,
                    expected_monthly_download_gb=D(download), expected_monthly_upload_gb=D(upload),
                    requires_public_ipv4=ipv4)


def test_the_seed_holds_the_25_plans(snapshot):
    rows = [i for i in snapshot.items if i.provider_id == "trusthost"]
    assert len(rows) == 25
    assert all(r.included_traffic_gb and r.attributes["overage_toman_per_gb"] == "900" for r in rows)


def test_traffic_leaving_the_server_is_free(snapshot):
    p = price_resource(jaraghe(download="5000", upload="40"), snapshot)
    assert p.status == PriceStatus.EXACT
    assert p.monthly_total_toman == D(495360)
    traffic = next(c for c in p.components if c.code == "traffic")
    assert traffic.status == LineStatus.INCLUDED and traffic.quantity == 40


def test_traffic_entering_beyond_the_quota_is_priced_at_the_published_rate(snapshot):
    # 100 GB included in Jaraghe: 150 GB in is 50 GB over, at 900 Toman/GB, on each of two servers
    p = price_resource(jaraghe(download="0", upload="150", quantity=2), snapshot)
    assert p.status == PriceStatus.EXACT
    over = next(c for c in p.components if c.code == "traffic.overage")
    assert (over.quantity, over.unit_price_toman, over.subtotal_toman) == (100, 900, 90000)
    assert p.monthly_total_toman == D(495360) * 2 + D(90000)


def test_the_stated_ipv4_is_included_at_no_cost(snapshot):
    p = price_resource(jaraghe(download="0", upload="0", quantity=2, ipv4=True), snapshot)
    assert p.status == PriceStatus.EXACT
    ip = next(c for c in p.components if c.code == "ipv4")
    assert (ip.status, ip.quantity, ip.subtotal_toman) == (LineStatus.INCLUDED, 2, 0)
    assert not any("IPv4 assumed" in a for a in p.assumptions)


def test_a_second_ipv4_is_not_guessed(snapshot):
    r = jaraghe(download="0", upload="0", ipv4=True)
    r.ipv4_count = D(2)
    p = price_resource(r, snapshot)
    assert any(u.component == "ipv4.extra" for u in p.unavailable)


def test_vat_is_a_separate_line(snapshot):
    p = price_resource(jaraghe(download="0", upload="0"), snapshot, BillingContext(include_tax=True))
    assert [(t.code, t.subtotal_toman) for t in p.tax_lines] == [("tax.vat", D(49536))]


def test_a_stated_zero_ipv4_is_not_assumed_and_a_stated_extra_price_is_used(snapshot):
    # a provider that says no address comes with the plan: the address is not free; with its price for one, priced
    row = next(i for i in snapshot.items if i.provider_id == "trusthost" and i.sku == "جرقه")
    for attrs, expect in (({"ipv4_included": 0}, "unavailable"), ({"ipv4_included": 0, "ipv4_extra_toman": "150000"}, "priced"),
                          ({"ipv4_included": 1, "ipv4_extra_toman": "150000"}, "second")):
        snap = _with(snapshot, row, attrs)
        r = jaraghe(download="0", upload="0", ipv4=True)
        if expect == "second":
            r.ipv4_count = D(2)
        p = price_resource(r, snap)
        if expect == "unavailable":
            assert any(u.component == "ipv4.extra" for u in p.unavailable)
            assert not any(c.status == LineStatus.ASSUMED_INCLUDED for c in p.components)
        else:
            extra = next(c for c in p.components if c.code == "ipv4.extra")
            assert (extra.quantity, extra.subtotal_toman) == (1, D(150000))


def _with(snapshot, row, attrs):
    from pricing_engine.catalog import CatalogSnapshot

    changed = row.model_copy(update={"attributes": {**row.attributes, **attrs}})
    return CatalogSnapshot(providers=snapshot.providers, policy=snapshot.policy, billing_rules=snapshot.billing_rules,
                           equivalence_rules=snapshot.equivalence_rules, recommendation_rules=snapshot.recommendation_rules,
                           snapshot_at=snapshot.snapshot_at,
                           items=[changed if i.id == row.id else i for i in snapshot.items])


def test_a_quota_that_counts_both_directions_says_so_without_an_assumption(snapshot):
    import copy

    from pricing_engine.catalog import CatalogSnapshot

    policy = copy.deepcopy(snapshot.policy)
    policy["providers"]["trusthost"]["included_traffic_direction"] = "both"
    snap = CatalogSnapshot(providers=snapshot.providers, policy=policy, billing_rules=snapshot.billing_rules,
                           equivalence_rules=snapshot.equivalence_rules, recommendation_rules=snapshot.recommendation_rules,
                           snapshot_at=snapshot.snapshot_at, items=snapshot.items)
    # جرقه's 100 GB: 60 down + 30 up fits; the engine doesn't hedge about the direction
    p = price_resource(jaraghe(download="60", upload="30"), snap)
    assert p.status == PriceStatus.EXACT
    assert not any("direction" in a for a in p.assumptions)
