"""PaastaCloud's app plans and disk rates, read from its pricing page as the price reader got it on 2026-12-19, and
again on 2026-12-26, when the same page came in more pieces."""

import gzip
import json
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from pricing_engine import Resource
from pricing_engine.models import LineStatus, PriceStatus
from pricing_engine.pricing import price_resource
from pricing_engine.size_table import offers_for, paas_table
from provider_adapters import PaastaAdapter, ParseError, RawCatalog, plan_sync
from provider_adapters.paasta import flight_text

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "providers"
NOW = datetime(2026, 12, 19, tzinfo=UTC)
PAGE = gzip.decompress((FIX / "paasta-2026-12-19.html.gz").read_bytes()).decode("utf-8")


def rows(content=PAGE):
    a = PaastaAdapter()
    return {i.sku: i for i in a.normalize_catalog(RawCatalog(a.provider_id, a.source_url, NOW, content))}


def test_the_five_app_plans():
    by = rows()
    plans = {s: (i.cpu_cores, i.ram_gb, i.price_toman, i.hourly_price_toman) for s, i in by.items()
             if i.service_type == "paas"}
    assert plans == {
        "BASIC": (D("0.25"), D("0.25"), D(390000), D(542)),
        "STANDARD": (D("0.5"), D("0.5"), D(590000), D(820)),
        "PRO": (D(1), D(1), D(1090000), D(1514)),
        "PROPLUS": (D(2), D(4), D(2690000), D(3737)),
        "ULTRA": (D(4), D(8), D(4990000), D(6931)),
    }
    pp = by["PROPLUS"]
    assert pp.attributes["network_mbps"] == 20 and by["ULTRA"].attributes["network_mbps"] == 50
    assert pp.attributes["traffic_charged"] is False and pp.attributes["traffic_alert_gib"] is None
    assert by["BASIC"].attributes["traffic_alert_gib"] == 50
    # the 12-month price is ten months' ("دو ماه رایگان")
    assert pp.attributes["term_prices_toman"] == {"1": "2690000", "3": "8070000", "6": "16140000", "12": "26900000"}
    assert pp.source_url == "https://paasta.cloud/pricing"


def test_disk_is_priced_per_gib_by_region():
    disks = {i.name: (i.region, i.price_toman, i.attributes["min_gib"], i.attributes["max_gib"])
             for i in rows().values() if i.service_type == "storage_component"}
    assert disks["دیسک استاندارد (کلاستر ندا 1)"] == ("Tehran", D(30000), 5, 4096)
    assert disks["دیسک محلی (کلاستر ثمین 1)"] == ("Iran", D(20000), 5, 100)
    assert disks["دیسک پایدار اروپا (Hetzner 1)"] == ("Europe", D(30000), 10, 4096)
    assert len(disks) == 7


def test_unstated_terms_stay_unknown():
    pp = rows()["PROPLUS"]
    assert pp.tax_included is None and pp.cpu_shared is None and pp.storage_type is None


def test_live_equals_the_seed(snapshot):
    a = PaastaAdapter()
    plan = plan_sync(a, RawCatalog(a.provider_id, a.source_url, NOW, PAGE), snapshot.provider_items("paasta"))
    assert plan.status == "ok" and plan.changes == []


def test_a_quote_is_the_plan_with_traffic_included_and_disk_asked_for_apart(snapshot):
    r = Resource(id="app", service_type="paas", provider_id="paasta", sku="PROPLUS", requires_public_ipv4=False,
                 expected_monthly_download_gb=D(500), expected_monthly_upload_gb=D(50))
    priced = price_resource(r, snapshot)
    assert priced.status == PriceStatus.EXACT and priced.monthly_total_toman == D(2690000)
    assert next(c for c in priced.components if c.code == "traffic").status == LineStatus.INCLUDED
    with_disk = price_resource(r.model_copy(update={"storage_gb": D(10)}), snapshot)
    assert with_disk.status != PriceStatus.EXACT  # disk is per GiB by region, which a quote doesn't name


def test_never_in_the_server_table(snapshot):
    offers, missing = offers_for(snapshot, 2, 4, 25)
    assert "paasta" not in {o["provider_id"] for o in offers} | {m["provider_id"] for m in missing}


def test_the_paas_table_has_both_platforms_smallest_first(snapshot):
    t = paas_table(snapshot)
    two_four = [(p["provider_id"], p["plan"], p["monthly_toman"], p["disk_gb"]) for p in t["plans"]
                if (p["cpu"], p["ram_gb"]) == ("2", "4")]
    assert two_four == [("paasta", "PROPLUS", "2690000", "0"), ("liara", "PAAS-SATURN", "4125000", "40")]
    pp = next(p for p in t["plans"] if p["plan"] == "PROPLUS")
    assert pp["traffic"] == "not_charged" and pp["network_mbps"] == 20 and pp["vat_toman"] is None
    assert next(p for p in t["plans"] if p["plan"] == "PAAS-SATURN")["traffic"] == "not_published"
    assert {d["provider_id"] for d in t["disks"]} == {"paasta"} and len(t["disks"]) == 7
    cpus = [D(p["cpu"]) for p in t["plans"]]
    assert cpus == sorted(cpus)


# On 2026-12-25 the page began to send ProPlus's traffic alert, and each disk's prices a second time, as pieces of
# their own: a place holder in the card, and the piece in a later row of the payload. The read failed twice
# ("its card lacks the network speed or traffic alert") although nothing on the page had changed.
PAGE_IN_PIECES = gzip.decompress((FIX / "paasta-2026-12-26.html.gz").read_bytes()).decode("utf-8")


def test_a_page_sent_in_pieces_reads_the_same():
    assert '\\"آستانه هشدار ترافیک\\",\\"$L' in PAGE_IN_PIECES and ':props:plan:prices' in PAGE_IN_PIECES
    then, now = rows(), rows(PAGE_IN_PIECES)
    assert set(now) == set(then) and len(now) == 12
    for sku, item in now.items():
        assert item == then[sku], sku


def test_pieces_go_back_where_they_belong_once():
    def page(*rows_):
        return "".join(f"<script>self.__next_f.push({json.dumps([1, r])})</script>" for r in rows_)

    text = flight_text(page(
        '1:["$","div",null,{"children":["حافظه","$L2","$L9"]}]\n',
        '3:["$","$L7",null,{"plan":{"plan":"pro","prices":{"1":5}}}]\n4:["$","$L7",null,{"plan":{"plan":"pro",',
        '"prices":"$3:props:plan:prices","other":"$3:props:none"}}]\n',
        '2:["$","bdi",null,{"children":"۵۱۲ MiB"}]\n7:I[1,["a"],"Price"]\n',
    ))
    # the later row is in its place and not left as a row; a component's code and an unknown row stay as they were
    assert '{"children":["حافظه",["$","bdi",null,{"children":"۵۱۲ MiB"}],"$L9"]}' in text
    assert text.count("۵۱۲ MiB") == 1 and "\n2:" not in text and '7:I[1,["a"],"Price"]' in text and '"$L7"' in text
    # a value sent once is filled in where the page points back at it; a path that leads nowhere stays
    assert text.count('"prices":{"1":5}') == 2 and '"other":"$3:props:none"' in text


def _without(text: str, old: str, new: str) -> str:
    assert old in text
    return text.replace(old, new)


@pytest.mark.parametrize(("content", "match"), [
    ("<html>maintenance</html>", "no calculator data"),
    # the card's price widget and the calculator disagree
    (lambda p: _without(p, '\\"plan\\":\\"pro\\",\\"title\\"', '\\"plan\\":\\"pro2\\",\\"title\\"'), "card's price"),
    # a plan card without its network speed
    (lambda p: _without(p, "سرعت شبکه", "سرعت"), "network speed"),
])
def test_a_page_it_cannot_understand_fails_the_read(content, match):
    page = content(PAGE) if callable(content) else content
    with pytest.raises(ParseError, match=match):
        rows(page)
