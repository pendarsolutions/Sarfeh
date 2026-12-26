"""Server.ir's page shows its ten cheapest plans and keeps the others in a template it opens on «مشاهده سایر پلن‌ها».

Until 2026-12-26 only the ten in sight were read. Whenever a cheaper plan joined or left the page, the ten shifted
and the price record said five plans had left and five had come, at nearly every read. The page is the one the
reader got on 2026-12-26."""

import gzip
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from provider_adapters import ParseError, RawCatalog, ServerIrAdapter, plan_sync

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "providers"
NOW = datetime(2026, 12, 26, tzinfo=UTC)
PAGE = gzip.decompress((FIX / "serverir-2026-12-26.html.gz").read_bytes()).decode("utf-8")


def items(content=PAGE):
    a = ServerIrAdapter()
    return a.normalize_catalog(RawCatalog(a.provider_id, a.source_url, NOW, content))


def rows(content=PAGE):
    return {i.sku: i for i in items(content)}


def card(name, price, *, ram="4GB", badge=""):
    cells = "".join(f'<span class="item-data"><span><bdi>{v}</bdi></span></span>'
                    for v in ("2 vCore", ram, "40GB", "آپلود نامحدود دانلود 200GB", "رسپینا"))
    return ('<div class="isotope-item has-extra"><span class="item-data"><span class="sric-plan-name">'
            f'<span><bdi>{name}</bdi></span>{badge}</span></span>{cells}'
            f'<span class="item-data price" data-price-values=\'{{"month":{price}}}\'></span></div>')


def small_page(in_sight, others):
    return (f'<div class="isotope-grid">{"".join(in_sight)}</div>'
            f'<script type="text/html" data-sric-other-plans>{"".join(others)}</script>')


def test_the_plans_past_the_first_ten_are_read():
    by = rows()
    assert len(by) == 58
    assert list(by)[:10] == ["IRRB2011", "IRAT2022", "IRRB2022", "IRAF2-4024", "IRRB3024", "IRAF2-5044", "IRRB4044",
                             "IRAF2-4048", "IRRB6048", "Airo B20G11 NL"]
    big = by["IRRB3001632"]
    assert (big.price_toman, big.cpu_cores, big.ram_gb, big.storage_gb) == (D(10590000), D(16), D(32), D(300))
    assert big.included_traffic_gb == D(500) and big.tax_included is False
    assert (by["Airo B20G22 NL"].attributes["traffic_policy"], by["Airo B20G22 NL"].attributes["rate_limit_mbps"]) == (
        "unlimited_rate_limited", "20")
    assert not [s for s, i in by.items() if i.attributes["traffic_policy"] == "unknown"]


def test_fair_use_plans_state_no_limit_so_none_is_assumed():
    # «آپلود نامحدود / نامحدود منصفانه»: the note says a download pattern judged unusual gets the service limited
    plan = rows()["IRHIM1000"]
    assert (plan.price_toman, plan.cpu_cores, plan.ram_gb, plan.storage_gb) == (D(3768000), D(2), D(2), D(40))
    assert plan.attributes["traffic_policy"] == "fair_use"
    assert "fair_use_download_gb_per_day" not in plan.attributes and plan.included_traffic_gb is None
    assert plan.attributes["description_fa"].startswith("اگر الگوی دانلود")


def test_a_plan_is_named_without_its_badge():
    by = rows()
    assert by["IRAT2022"].price_toman == D(1340000)
    assert not [s for s in by if "پرفروش" in s]


def test_a_plan_is_the_same_row_in_sight_or_among_the_others():
    a = ServerIrAdapter()
    one, two, three = card("PLAN-A", 100), card("PLAN-B", 200), card("PLAN-C", 300)
    before = a.normalize_catalog(RawCatalog(a.provider_id, a.source_url, NOW, small_page([one, two], [three])))
    after = RawCatalog(a.provider_id, a.source_url, NOW, small_page([one, three], [two]))
    assert {i.sku for i in before} == {"PLAN-A", "PLAN-B", "PLAN-C"}
    assert plan_sync(a, after, before).changes == []


def test_a_plan_listed_twice_is_read_once_unless_its_terms_differ():
    assert [i.sku for i in items(small_page([card("PLAN-A", 100)], [card("PLAN-A", 100), card("PLAN-B", 200)]))] == [
        "PLAN-A", "PLAN-B"]
    with pytest.raises(ParseError, match="PLAN-A: listed twice with different terms"):
        items(small_page([card("PLAN-A", 100)], [card("PLAN-A", 150)]))
    with pytest.raises(ParseError, match="PLAN-A: listed twice with different terms"):
        items(small_page([card("PLAN-A", 100)], [card("PLAN-A", 100, ram="8GB")]))


def test_an_empty_template_fails_the_read():
    with pytest.raises(ParseError, match="template of the other plans has no product cards"):
        items(small_page([card("PLAN-A", 100)], []))


def test_a_badge_does_not_rename_a_plan():
    badge = '<span class="sric-plan-badges"><bdi class="sric-plan-badge">پرفروش</bdi></span>'
    assert [i.sku for i in items(small_page([card("PLAN-A", 100, badge=badge)], [card("PLAN-B", 200)]))] == [
        "PLAN-A", "PLAN-B"]
