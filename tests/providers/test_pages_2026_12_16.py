"""What the official pages of 16 December 2026 broke, read from those pages as the price reader got them."""

import gzip
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from provider_adapters import LiaraAdapter, ParseError, RawCatalog, ServerIrAdapter, plan_sync

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "providers"
NOW = datetime(2026, 12, 16, tzinfo=UTC)


def page(provider_id):
    return gzip.decompress((FIX / f"{provider_id}-2026-12-16.html.gz").read_bytes()).decode("utf-8")


def read(adapter, content=None):
    content = page(adapter.provider_id) if content is None else content
    return RawCatalog(adapter.provider_id, adapter.source_url, NOW, content)


def rows(adapter, content=None):
    return {i.sku: i for i in adapter.normalize_catalog(read(adapter, content))}


# ---------------------------------------------------------------- Server.ir


def test_serverir_reads_the_price_from_data_price_values():
    # the price moved from data-price (HTML strings) to data-price-values (numbers): every read failed from 2026-12-06
    by = rows(ServerIrAdapter())
    assert len(by) == 71  # the ten in sight and the 61 the page keeps for «مشاهده سایر پلن‌ها» (test_serverir_other_plans)
    assert {s: i.price_toman for s, i in list(by.items())[:10]} == {
        "IRFH2011": D(810000), "IRRB2011": D(990000), "IRFH2022": D(1150000), "IRRB2022": D(1390000),
        "IRFH3024": D(1590000), "IRAF2-4024": D(1590000), "IRRB6023": D(1605000), "IRRB3024": D(1890000),
        "IRFH4044": D(1890000), "IRTP20011-5": D(1900000)}
    small = by["IRFH2011"]
    assert (small.cpu_cores, small.ram_gb, small.storage_gb, small.datacenter) == (D(1), D(1), D(20), "Pardis")
    assert small.cpu_shared is True and small.tax_included is False
    assert small.attributes["term_prices_raw"]["year"] == 8748000  # kept, never applied


def test_serverir_traffic_from_the_split_cell_and_its_notes():
    by = rows(ServerIrAdapter())
    assert by["IRFH3024"].attributes["traffic_policy"] == "included_quota"
    assert by["IRFH3024"].included_traffic_gb == D(200)
    assert by["IRFH3024"].attributes["description_fa"].startswith("ترافیک آپلود نامحدود")
    # the same plan as before under the datacenter's new spelling, so it isn't read as a new row
    afra = by["IRAF2-4024"]
    assert afra.datacenter == "Afranet-Afra"
    assert (afra.attributes["traffic_policy"], afra.attributes["rate_limit_mbps"]) == ("unlimited_rate_limited", "8")
    # «نامحدود، سرعت 10 مگابیت»; the port speed (پهنای باند: 1Gbps) is not a traffic limit
    assert (by["IRTP20011-5"].attributes["traffic_policy"], by["IRTP20011-5"].attributes["rate_limit_mbps"]) == (
        "unlimited_rate_limited", "10")
    assert not [s for s, i in by.items() if i.attributes["traffic_policy"] == "unknown"]


def test_serverir_plans_still_listed_keep_their_identity(snapshot):
    a = ServerIrAdapter()
    plan = plan_sync(a, read(a), snapshot.provider_items("serverir"))
    assert plan.status in ("ok", "warning")
    assert not [w for w in plan.warnings if "key SKUs" in w]


def test_serverir_cards_without_a_price_fail_the_read():
    a = ServerIrAdapter()
    with pytest.raises(ParseError, match="none had a price"):
        rows(a, page("serverir").replace("data-price-values", "data-price-gone"))


def test_serverir_old_layout_still_read():
    a = ServerIrAdapter()
    old = gzip.decompress((FIX / "serverir-2026-10-04.html.gz").read_bytes()).decode("utf-8")
    assert len(rows(a, old)) == 24


# ---------------------------------------------------------------- Liara


def test_liara_reads_the_table_layout():
    # the plans became columns under a header row: every read failed from 2026-12-15 with "no ... plan cards found"
    by = rows(LiaraAdapter())
    assert len(by) == 23
    saturn = by["IAAS-SATURN"]
    assert (saturn.cpu_cores, saturn.ram_gb, saturn.storage_gb) == (D(2), D(4), D(40))
    assert (saturn.price_toman, saturn.hourly_price_toman) == (D(2650000), D(3680))
    assert by["IAAS-ERIS"].price_toman == D(24600000)
    assert by["PAAS-EARTH"].ram_gb == D("0.512") and by["PAAS-EARTH"].cpu_cores == D("0.5")
    assert by["DBAAS-PLUTO"].price_toman == D(22000000)
    assert by["IAAS-DOWNLOAD"].price_toman == D(2500) and by["IAAS-UPLOAD"].price_toman == D(0)
    assert (by["IAAS-IPV4"].price_toman, by["IAAS-IPV4"].hourly_price_toman) == (D(300000), D(417))


def test_liara_paas_and_dbaas_rows_are_the_basic_level():
    by = rows(LiaraAdapter())
    assert {i.attributes.get("service_tier") for s, i in by.items() if s.startswith(("PAAS", "DBAAS"))} == {"basic"}
    assert "service_tier" not in by["IAAS-SATURN"].attributes


def test_liara_another_level_shown_first_fails_the_read():
    a = LiaraAdapter()
    content = page("liara").replace('data-gtm-tier="Basic"', 'data-gtm-tier="Gold"', 1)
    with pytest.raises(ParseError, match="Gold"):
        rows(a, content)


def test_liara_a_column_it_cannot_find_fails_the_read():
    a = LiaraAdapter()
    with pytest.raises(ParseError, match="قیمت ساعتی"):
        rows(a, page("liara").replace("قیمت ساعتی", "قیمت روزانه"))
