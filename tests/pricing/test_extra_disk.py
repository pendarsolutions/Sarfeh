"""Disk added to a plan at the provider's stated price a GB (Sepehr Sabz: 5,000 Toman, up to 500 GB on a plan)."""

from decimal import Decimal as D

from pricing_engine import compare_resource, price_resource
from pricing_engine.equivalence import _workload
from pricing_engine.models import BillingContext, PriceStatus, Resource
from pricing_engine.size_table import offers_for

TAXED = BillingContext(include_tax=True)


def server(disk, provider="sepehrsabz", sku="vps-tic/jump"):
    return Resource(id="web", provider_id=provider, sku=sku, service_type="compute_vm", cpu_cores=D(2), ram_gb=D(4),
                    storage_gb=D(disk), requires_public_ipv4=True, expected_monthly_download_gb=D(0),
                    expected_monthly_upload_gb=D(0))


def test_disk_beyond_the_plans_is_a_priced_line_and_is_taxed(snapshot):
    q = price_resource(server(50), snapshot, TAXED)
    assert q.status == PriceStatus.EXACT
    lines = {c.code: c for c in q.components}
    assert lines["plan"].subtotal_toman == D(977500)
    # «پرش» has 10 GB of disk: 40 more at 5,000 Toman each
    assert (lines["storage.extra"].quantity, lines["storage.extra"].unit_price_toman) == (D(40), D(5000))
    assert q.monthly_total_toman == D(1177500) and q.monthly_tax_toman == D(117750)


def test_a_plan_big_enough_buys_no_extra_disk(snapshot):
    q = price_resource(server(10), snapshot, TAXED)
    assert q.status == PriceStatus.EXACT and q.monthly_total_toman == D(977500)
    assert not any(c.code == "storage.extra" for c in q.components)


def test_more_than_the_provider_sells_has_no_price(snapshot):
    q = price_resource(server(511), snapshot, TAXED)  # 10 GB + the slider's 500 is the most
    assert q.status != PriceStatus.EXACT
    assert any(u.component == "storage.extra" and "at most 510" in u.reason for u in q.unavailable)
    assert price_resource(server(510), snapshot, TAXED).status == PriceStatus.EXACT


def test_a_provider_with_no_stated_price_for_extra_disk_is_still_unpriced(snapshot):
    q = price_resource(server(50, "mahancloud", "SSD40-4-2-200"), snapshot, TAXED)  # a 40 GB plan
    assert q.status != PriceStatus.EXACT
    assert any(u.component == "storage.extra" and "not in the seed" in u.reason for u in q.unavailable)


def test_the_plan_counts_as_holding_the_disk_it_can_be_given(snapshot):
    src = server(50, "serverir", "IRFH5024")
    row = snapshot.find_one("sepehrsabz", sku="vps-tic/jump")

    def compared(disk):
        s = src.model_copy(update={"storage_gb": D(disk)})
        cand = _workload(s, provider_id="sepehrsabz", sku=row.sku, billing_mode="monthly", storage_type=row.storage_type)
        return compare_resource(s, cand, snapshot, candidate_row=row)

    disk = {c.constraint_id: c for c in compared(50).constraints}
    assert all(c.passed for c in disk.values() if "storage_gb" in c.detail)
    assert any("candidate 50" in c.detail for c in disk.values())
    assert any("storage_gb" in c.detail and not c.passed for c in compared(600).constraints)  # past 510 it can't


def test_the_size_table_shows_the_disk_bought_and_what_it_adds(snapshot):
    offers, missing = offers_for(snapshot, 2, 4, 25)
    o = next(o for o in offers if o["provider_id"] == "sepehrsabz")
    assert (o["plan_name"], o["cpu"], o["ram_gb"], o["disk_gb"]) == ("پرش", "2", "4", "25")
    assert (o["monthly_toman"], o["vat_toman"]) == ("1052500", "105250")  # 977,500 + 15 GB; VAT beside it
    assert {"id": "extra_disk", "gb": "15", "toman": "75000", "plan_disk_gb": "10"} in o["conditions"]
    assert {"id": "ipv4_included"} in o["conditions"] and {"id": "thirty_day_plan"} in o["conditions"]
    assert {"id": "terms_by_provider", "date": "2026-12-21",
            "topics": ["traffic", "ip", "cpu", "tax"]} in o["conditions"]
    assert o["cpu_shared"] is True and o["cluster"] is None and o["included_traffic_gb"] == "50"
    # 8 cores / 16 GB / 200 GB: «توربو» with 20 GB of its own, on the uplinks that write it so
    big = next(o for o in offers_for(snapshot, 8, 16, 200)[0] if o["provider_id"] == "sepehrsabz")
    assert big["monthly_toman"] == "3315000" and big["plan"] in ("vps-tic/turb", "vps-asiatech/turbo")
    assert {"id": "extra_disk", "gb": "180", "toman": "900000", "plan_disk_gb": "20"} in big["conditions"]
    # nothing it sells has 16 cores
    assert {"provider_id": "sepehrsabz", "reason": "nothing_this_size"} in offers_for(snapshot, 16, 32, 100)[1]
