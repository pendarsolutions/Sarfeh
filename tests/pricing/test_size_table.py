"""The public price table: one server size at every provider, each figure as the provider published it."""

import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest

from pricing_engine import load_seed_snapshot
from pricing_engine.size_table import DISKS_GB, MEMORY_FOR, offers_for, size_table

ROOT = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def snapshot():
    return load_seed_snapshot()


@pytest.fixture(scope="module")
def table(snapshot):
    return size_table(snapshot)


def test_every_size_in_the_grid_is_priced(table):
    assert len(table["sizes"]) == sum(len(m) for m in MEMORY_FOR.values()) * len(DISKS_GB)
    assert all(s["offers"] for s in table["sizes"])  # at least one provider sells every size shown


def test_an_offer_covers_the_size_and_the_cheapest_comes_first(table):
    for s in table["sizes"]:
        prices = [Decimal(o["monthly_toman"]) for o in s["offers"]]
        assert prices == sorted(prices)
        assert len({o["provider_id"] for o in s["offers"]}) == len(s["offers"])  # one entry per provider
        for o in s["offers"]:
            assert Decimal(o["cpu"]) >= s["cpu"] and Decimal(o["ram_gb"]) >= s["ram_gb"]
            assert Decimal(o["disk_gb"]) >= s["disk_gb"]
            assert o["source_url"] and o["read_on"], o  # every price can be checked against its page
            assert {"cluster", "generation", "disk_type", "datacenter"} <= set(o)  # what the page reads, always there
        assert s["offers"][0]["times_cheapest"] == "1.0"
        ranked = {o["provider_id"] for o in s["offers"]} | {m["provider_id"] for m in s["missing"]}
        assert ranked == set(table["providers"])  # every provider is either ranked or explained


def test_two_cores_four_gb_and_fifty_gb_of_disk(snapshot):
    offers, missing = offers_for(snapshot, 2, 4, 50)
    by = {o["provider_id"]: o for o in offers}
    assert [o["provider_id"] for o in offers] == ["trusthost", "mobinhost", "mahancloud", "sepehrsabz", "chabokan",
                                                  "asiatech", "serverir", "aviato", "hostiran", "parspack",
                                                  "arvancloud", "ferdowsi", "liara", "iranserver"]
    # Ferdowsi Cloud's 2-core 4 GB plan has 25 GB of disk, so this size is CI-2; one IP comes with it, and its
    # traffic is unlimited under fair use with no limit stated
    assert (by["ferdowsi"]["plan"], by["ferdowsi"]["cpu"], by["ferdowsi"]["monthly_toman"]) == ("CI-2", "4", "2286000")
    assert by["ferdowsi"]["traffic"] == "fair_use" and by["ferdowsi"]["vat_toman"] is None
    assert by["ferdowsi"]["conditions"] == [{"id": "ipv4_included"}]
    # Asiatech's 2-core 4 GB VPS has 40 GB of disk, so this size is its next plan up; its terms add VAT at a rate
    # they don't give, so none is added and the page says the figure is before it
    assert (by["asiatech"]["plan"], by["asiatech"]["cpu"], by["asiatech"]["monthly_toman"]) == ("AT-VPS-G1", "4", "1517450")
    assert by["asiatech"]["vat_toman"] is None and {"id": "vat_rate_not_stated"} in by["asiatech"]["conditions"]
    # Mahan Cloud's 2-core 4 GB plans have 40 and 70 GB of disk: 70 is the one that holds 50; its traffic is a monthly
    # amount with no direction stated, which the size (no traffic) doesn't reach
    assert (by["mahancloud"]["plan"], by["mahancloud"]["disk_gb"], by["mahancloud"]["monthly_toman"]) == (
        "SSD70-4-2-200", "70", "997000")
    assert by["mahancloud"]["vat_toman"] is None and by["mahancloud"]["cpu_shared"] is None
    # Aviato's 2 vCPU plan has 30 GB of disk, so its entry this size is its next plan up; its quota is traffic
    # entering the server, as with TrustHost
    assert (by["aviato"]["plan"], by["aviato"]["cpu"], by["aviato"]["disk_gb"], by["aviato"]["monthly_toman"]) == (
        "Growth", "4", "75", "1750000")
    assert (by["aviato"]["included_traffic_gb"], by["aviato"]["included_traffic_direction"]) == ("450", "upload")
    assert by["aviato"]["outbound_traffic_free"] is True
    # TrustHost's quota is traffic entering the server; the size has none, so the plan is its price
    assert (by["trusthost"]["plan"], by["trusthost"]["monthly_toman"], by["trusthost"]["included_traffic_gb"]) == (
        "آغاز", "737280", "200")
    assert (by["mobinhost"]["plan"], by["mobinhost"]["monthly_toman"]) == ("IR-VPS-6GB", "995000")
    assert by["mobinhost"]["included_traffic_gb"] == "100" and by["mobinhost"]["traffic"] == "included_quota"
    # ArvanCloud has no plans: the size is built from its component prices, at its cheapest class
    assert (by["arvancloud"]["kind"], by["arvancloud"]["plan"], by["arvancloud"]["monthly_toman"]) == (
        "components", "basic", "2019000")
    assert (by["parspack"]["kind"], by["parspack"]["monthly_toman"]) == ("by_size", "1885950")
    # Liara sells no 50 GB disk below its 4 vCPU plan, so its entry is bigger than the size asked for
    assert (by["liara"]["cpu"], by["liara"]["ram_gb"], by["liara"]["disk_gb"]) == ("4", "8", "80")
    assert by["liara"]["times_cheapest"] == "6.5"  # 4,800,000 against TrustHost's 737,280
    # HostIran's traffic is free (as it stated in writing), so its plan is its price, and the page says whose word
    # the terms are. Its cheapest plan this size is in its economy cluster, and the offer says so.
    assert (by["hostiran"]["plan"], by["hostiran"]["monthly_toman"], by["hostiran"]["traffic"]) == (
        "Cost-Optimized 4 (Economy)", "1770000", "unlimited")
    assert (by["hostiran"]["cluster"], by["hostiran"]["generation"], by["hostiran"]["disk_type"]) == (
        "کلاستر اقتصادی", "G8", "ssd")
    assert {"id": "terms_by_provider", "date": "2026-11-29"} in by["hostiran"]["conditions"]
    assert not any(c["id"] == "traffic_not_stated" for o in by.values() for c in o["conditions"])
    # a provider that doesn't name its clusters, or an offer built from component prices or by size, names none
    assert all((by[p]["cluster"], by[p]["generation"]) == (None, None) for p in ("mobinhost", "arvancloud", "parspack"))
    assert missing == [{"provider_id": "abrha", "reason": "starting_price_only"}]


def test_vat_is_beside_the_price_never_inside_it(snapshot):
    offers, _ = offers_for(snapshot, 2, 4, 50)
    by = {o["provider_id"]: o for o in offers}
    # Server.ir, TrustHost and Sepehr Sabz are the providers whose sources state their VAT: 10% of 1,690,000, of
    # 737,280 and of 1,177,500
    assert (by["serverir"]["monthly_toman"], by["serverir"]["vat_toman"]) == ("1690000", "169000")
    assert (by["trusthost"]["monthly_toman"], by["trusthost"]["vat_toman"]) == ("737280", "73728")
    assert (by["sepehrsabz"]["monthly_toman"], by["sepehrsabz"]["vat_toman"]) == ("1177500", "117750")
    assert all(o["vat_toman"] is None for pid, o in by.items() if pid not in ("serverir", "trusthost", "sepehrsabz"))


def test_vat_charged_only_on_request_is_said_not_added(snapshot):
    # Aviato: VAT is 10%, but not charged to individual accounts unless asked (its statement of 2026-12-14). The
    # price is what is paid, so no VAT amount; the offer says when VAT applies, and which terms are Aviato's word.
    offers, _ = offers_for(snapshot, 2, 4, 25)
    aviato = next(o for o in offers if o["provider_id"] == "aviato")
    assert (aviato["monthly_toman"], aviato["vat_toman"]) == ("960000", None)
    assert (aviato["cpu_shared"], aviato["disk_type"], aviato["datacenter"]) == (True, "ssd_or_nvme", "Aviato (Kerman)")
    assert {"id": "vat_on_request", "percent": "10"} in aviato["conditions"]
    assert {"id": "terms_by_provider", "date": "2026-12-14",
            "topics": ["ip", "cpu", "disk", "datacenter", "tax"]} in aviato["conditions"]


def test_what_a_figure_assumes_or_leaves_out_is_said_with_it(snapshot):
    offers, _ = offers_for(snapshot, 2, 4, 50)
    by = {o["provider_id"]: o["conditions"] for o in offers}
    # plan providers don't say an address comes with the plan; the two that price one have it in the figure
    assert by["mobinhost"] == by["serverir"] == by["iranserver"] == [{"id": "ipv4_assumed"}]
    assert by["arvancloud"] == [{"id": "ipv4_priced", "toman": "195000"}]
    assert by["liara"] == [{"id": "ipv4_priced", "toman": "200000"}]
    # Chabokan sells 30 days, and ParsPack's price list mentions a setup fee that a monthly figure can't hold
    assert by["chabokan"] == [{"id": "ipv4_assumed"}, {"id": "thirty_day_plan"}]
    assert by["parspack"] == [{"id": "ipv4_assumed"}, {"id": "setup_fee", "days": 7}]


def test_a_cpu_model_a_user_reported_is_shown_with_its_plan(snapshot):
    from pricing_engine.size_table import cpu_models

    reports = [
        {"provider_id": "serverir", "plan": "IRFH5024", "cpu_model": "Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz",
         "reported_on": "2026-11-20"},
        {"provider_id": "serverir", "plan": "IRFH5024", "cpu_model": "Intel(R)  Xeon(R) Gold 6248R CPU @ 3.00GHz",
         "cpu_mhz": 2993, "reported_on": "2026-11-25"},
        {"provider_id": "parspack", "plan": None, "cpu_model": "QEMU Virtual CPU version 2.5+", "reported_on": "2026-11-25"},
    ]
    models = cpu_models(reports)
    # the newest report wins, and the count says there were two
    assert models[("serverir", "IRFH5024")] == {"model": "Intel(R) Xeon(R) Gold 6248R CPU @ 3.00GHz", "hidden": False,
                                                 "mhz": "2993", "reported_on": "2026-11-25", "reports": 2}
    assert models[("parspack", None)]["hidden"] is True  # the host shows its guests a made-up processor

    table = size_table(snapshot, reports)
    size = next(s for s in table["sizes"] if (s["cpu"], s["ram_gb"], s["disk_gb"]) == (2, 4, 50))
    by = {o["provider_id"]: o for o in size["offers"]}
    assert by["serverir"]["cpu_model"]["model"].startswith("Intel(R) Xeon(R) Gold 6248R")
    assert by["parspack"]["cpu_model"]["hidden"] is True  # ParsPack prices by size: a report without a plan is its
    assert "cpu_model" not in by["mobinhost"]
    assert all("cpu_model" not in o for s in size_table(snapshot, [])["sizes"] for o in s["offers"])


def test_a_provider_that_sells_nothing_this_large_is_named_not_dropped(snapshot):
    offers, missing = offers_for(snapshot, 16, 64, 400)
    assert {"provider_id": "chabokan", "reason": "nothing_this_size"} in missing
    assert "chabokan" not in {o["provider_id"] for o in offers}


def test_amounts_are_exact_strings(table):
    text = json.dumps(table)
    assert json.loads(text, parse_float=lambda s: pytest.fail(f"float {s} in the table")) == table
    assert all(isinstance(o["monthly_toman"], str) for s in table["sizes"] for o in s["offers"])


def test_the_published_file_matches_the_catalog():
    spec = importlib.util.spec_from_file_location("build_price_table", ROOT / "scripts" / "build_price_table.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    # compared as a flag: pytest's diff of two ~300 KB lines takes minutes
    same = build.OUT.read_text(encoding="utf-8") == build.render()
    assert same, "run: python scripts/build_price_table.py"
