"""Plain HTML pages from the price table (scripts/static_pages.py), for search engines and readers without scripts."""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
import static_pages as sp  # noqa: E402

SITE = "https://pendarsolutions.ir/sarfeh/"
SHELL = (
    '<!doctype html><html lang="fa" dir="rtl"><head>'
    '<link rel="icon" href="/sarfeh/favicon.svg" type="image/svg+xml" />'
    '<link rel="stylesheet" crossorigin href="/sarfeh/assets/site-x.css">'
    '<link rel="alternate" type="application/json" href="../prices.json" title="Price table" />'
    "<title>t</title></head><body><div id=\"root\"></div></body></html>"
)


def offer(pid, toman, cpu=2, ram=4, disk=50, times="1.0", **extra):
    return {
        "provider_id": pid, "kind": "plan", "plan": f"{pid}-{cpu}", "plan_name": f"Plan {cpu}", "monthly_toman": toman,
        "vat_toman": None, "times_cheapest": times, "cpu": str(cpu), "ram_gb": str(ram), "disk_gb": str(disk),
        "cpu_shared": True, "disk_type": "nvme", "traffic": "unlimited", "included_traffic_gb": None,
        "datacenter": "Tehran", "source_url": f"https://www.{pid}.ir/prices", "read_on": "2026-12-06", "conditions": [],
        **extra,
    }


def table(with_beta=True):
    providers = {
        "alpha": {"name_fa": "آلفا", "name_en": "Alpha", "website": "https://alpha.ir/"},
        "beta": {"name_fa": "بتا", "name_en": "Beta", "website": "https://beta.ir/"},
    }
    beta = [offer("beta", "2500000", times="2.5", cluster="Pro", generation="G9")] if with_beta else []
    return {
        "schema": 1, "catalog_date": "2026-12-06", "providers": providers,
        "sizes": [
            {"cpu": 2, "ram_gb": 4, "disk_gb": 50, "offers": [offer("alpha", "1000000", vat_toman="100000"), *beta],
             "missing": []},
            {"cpu": 4, "ram_gb": 8, "disk_gb": 50, "offers": [offer("alpha", "1800000", cpu=4, ram=8)],
             "missing": [{"provider_id": "beta", "reason": "nothing_this_size"}]},
            {"cpu": 2, "ram_gb": 4, "disk_gb": 100, "offers": [offer("alpha", "1200000", disk=100)], "missing": []},
        ],
    }


def site_folder(tmp_path, data=None):
    www = tmp_path / "www"
    (www / "prices").mkdir(parents=True)
    (www / "prices" / "index.html").write_text(SHELL, encoding="utf-8")
    (www / "index.html").write_text("<html><head><title>home</title></head><body></body></html>", encoding="utf-8")
    (www / "prices.json").write_text(json.dumps(data or table()), encoding="utf-8")
    return www


def read(path):
    return path.read_text(encoding="utf-8")


def test_dates_in_the_solar_hijri_calendar():
    assert sp.jalali("2026-12-06") == "۱۵ آذر ۱۴۰۵"
    assert sp.jalali("2024-03-20T08:00:00+00:00") == "۱ فروردین ۱۴۰۳"  # Nowruz, after a leap year
    assert sp.money("20574439") == "۲۰٬۵۷۴٬۴۳۹"


def test_a_page_per_size_and_per_provider_with_the_figures_as_stated(tmp_path):
    www = site_folder(tmp_path)
    made = sp.write(www, SITE)
    assert made == ["/sarfeh/prices/2cpu-4gb/", "/sarfeh/prices/4cpu-8gb/", "/sarfeh/prices/alpha/", "/sarfeh/prices/beta/"]

    size = read(www / "prices" / "2cpu-4gb" / "index.html")
    assert "<h1>قیمت سرور ابری ۲ هسته و ۴ گیگابایت رم</h1>" in size
    assert '<link rel="canonical" href="https://pendarsolutions.ir/sarfeh/prices/2cpu-4gb/">' in size
    assert '<link rel="stylesheet" crossorigin href="/sarfeh/assets/site-x.css">' in size
    assert 'rel="alternate"' not in size  # only the icons and the stylesheet come from the price page
    assert "۱٬۰۰۰٬۰۰۰" in size and "به‌علاوه ۱۰۰٬۰۰۰ مالیات" in size
    assert "۲٫۵ برابر ارزان‌ترین" in size
    assert "سطح سرویس: Pro، نسل G9" in size
    # the other disk of the same size, linked to the interactive comparison
    assert 'href="/sarfeh/prices/?cpu=2&amp;ram=4&amp;disk=100"' in size and "۱٬۲۰۰٬۰۰۰" in size

    beta = read(www / "prices" / "beta" / "index.html")
    assert "<h1>قیمت سرور ابری بتا</h1>" in beta
    assert "۲ از ۲" in beta  # where it stands at 2 vCPU / 4 GB
    assert "پلنی که این اندازه را پوشش دهد ندارد" in beta  # and why it has no price at 4 vCPU / 8 GB
    alpha = read(www / "prices" / "alpha" / "index.html")
    assert "در ۲ اندازه، ارزان‌ترین ارائه‌دهنده است." in alpha

    sitemap = read(www / "sitemap.xml")
    for path in made:
        assert f"<loc>https://pendarsolutions.ir{path}</loc><lastmod>2026-12-06</lastmod>" in sitemap
    assert "<loc>https://pendarsolutions.ir/sarfeh/</loc>" in sitemap
    assert '<link rel="canonical" href="https://pendarsolutions.ir/sarfeh/" />' in read(www / "index.html")


def test_the_price_page_carries_its_first_comparison_once_however_often_it_is_written(tmp_path):
    www = site_folder(tmp_path)
    sp.write(www, SITE)
    sp.write(www, SITE)
    page = read(www / "prices" / "index.html")
    assert page.count("<!--static-->") == 1 and page.count('rel="canonical"') == 1
    root = re.search(r'<div id="root"><!--static-->(.*?)<!--/static--></div>', page, re.S).group(1)
    assert "۲ ارائه‌دهنده برای ۲ هسته پردازنده، ۴ گیگابایت رم و ۵۰ گیگابایت دیسک" in root
    assert 'href="/sarfeh/prices/beta/"' in root


def test_a_provider_that_left_the_table_loses_its_page(tmp_path):
    www = site_folder(tmp_path)
    sp.write(www, SITE)
    assert (www / "prices" / "beta" / "index.html").exists()
    (www / "prices.json").write_text(json.dumps(table(with_beta=False)), encoding="utf-8")
    made = sp.write(www, SITE)
    assert "/sarfeh/prices/beta/" not in made
    assert not (www / "prices" / "beta").exists()
    assert (www / "prices" / "alpha" / "index.html").exists()
    assert "/sarfeh/prices/beta/" not in read(www / "sitemap.xml")


def test_nothing_without_a_built_price_page(tmp_path):
    www = tmp_path / "www"
    www.mkdir()
    (www / "prices.json").write_text(json.dumps(table()), encoding="utf-8")
    assert sp.write(www, SITE) == []
    assert sorted(p.name for p in www.iterdir()) == ["prices.json"]


def test_data_is_escaped(tmp_path):
    data = table()
    data["sizes"][0]["offers"][0]["plan_name"] = '<script>alert("x")</script>'
    www = site_folder(tmp_path, data)
    sp.write(www, SITE)
    page = read(www / "prices" / "2cpu-4gb" / "index.html")
    assert "<script>" not in page and "&lt;script&gt;" in page


def test_vat_conditions_are_worded():
    # Asiatech adds VAT at a rate it doesn't give; Aviato charges it only on request: neither is in the figure
    assert sp.condition_text({"id": "vat_rate_not_stated"}) == "مالیات بر ارزش افزوده به این قیمت اضافه می‌شود؛ نرخش را نگفته است"
    assert "۱۰٪" in sp.condition_text({"id": "vat_on_request", "percent": "10"})


def test_a_sas_disk_is_named():
    # TrustHost's feed has said SAS since 2026-12-24; until the type was known here its disk read as just «دیسک»
    assert sp.specs_text(offer("alpha", "1000000", disk_type="sas")).endswith("گیگ SAS")
    assert sp.specs_text(offer("alpha", "1000000", disk_type="something new")).endswith("گیگ دیسک")
