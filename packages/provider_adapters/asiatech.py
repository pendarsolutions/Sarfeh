"""Asiatech (آسیاتک) adapter - reads the VPS plans on cloud.ir's tariff page.

cloud.ir («کلود دات آی‌آر») is Asiatech's cloud: its about page says the infrastructure is in Asiatech's datacenters,
and its terms are Asiatech's. The tariff page https://cloud.ir/price-by-region/ lists plan boxes in its plain HTML, in
Rial a month. Read here: the VPS plans (AT-VPS-B1 ... AT-VPS-A2), each with its RAM, cores, disk, one free IP and a
monthly "base traffic" amount.

Left out:
* the cloud server packages on the same page (پایه / عمومی / پیشرفته ۱-۳): they charge traffic at «۲۵,۰۰۰ ریال
  هزینه ترافیک» with no unit, and say «۱ عدد IP» without saying whether it is free, so they can't be priced without
  guessing;
* the MikroTik router plan, the "call us" enterprise package and the one-day demo.

Stated, and kept: VAT is added to every invoice at the tax authority's rate (terms, clause 11; the calculator's
totals say "without VAT"), so prices exclude it, but no rate is given and none is added. Not stated, and left unset:
which direction the base traffic counts, what traffic beyond it costs, disk type, and whether the VPS's CPUs are
shared (clause 32 says "cloud service" resources are shared; the VPS plans aren't named there). The page lists the
free IP and IPv6 separately; the IP's version isn't written, so it is kept as `ip_free_count`, not as an IPv4.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from pricing_engine.models import CatalogItem

from .base import HttpAdapterMixin, ParseError, RawCatalog, base_item, parse_number, to_ascii_digits

SKU = re.compile(r"^AT-VPS-[A-Z]\d+$")
PRICE = re.compile(r"^([\d,]+)\s*ریال\s*/\s*ماهانه$")
SPECS = {  # label in the box -> (field, value pattern)
    "حافظه": ("ram", re.compile(r"^(\d+)\s*GB$")),
    "پردازنده": ("cpu", re.compile(r"^(\d+)\s*Core$")),
    "دیسک": ("disk", re.compile(r"^(\d+)\s*GB$")),
    "IP رایگان": ("ip_free", re.compile(r"^(\d+)\s*عدد$")),
    "ترافیک پایه": ("traffic", re.compile(r"^(\d+)\s*GB$")),
}


class AsiatechAdapter(HttpAdapterMixin):
    provider_id = "asiatech"
    source_url = "https://cloud.ir/price-by-region/"
    scope = {("compute_vm", "vps")}
    key_skus = {"AT-VPS-B1", "AT-VPS-B2", "AT-VPS-G1"}

    def normalize_catalog(self, raw: RawCatalog) -> list[CatalogItem]:
        soup = BeautifulSoup(raw.content, "lxml")
        items: list[CatalogItem] = []
        for box in soup.select("div.boxprice"):
            headings = [h.get_text(" ", strip=True) for h in box.select(".elementor-heading-title")]
            if not headings or not SKU.match(headings[0]):
                continue
            sku = headings[0]
            price_text = to_ascii_digits(headings[1] if len(headings) > 1 else "")
            m = PRICE.match(re.sub(r"\s+", " ", price_text).strip())
            if not m:
                raise ParseError(f"{sku}: monthly price {price_text!r} not recognised")
            specs: dict[str, str] = {}
            features: list[str] = []
            for li in box.select(".elementor-icon-list-text"):
                label_el = li.find("b")
                label = label_el.get_text(" ", strip=True) if label_el else ""
                value = to_ascii_digits(li.get_text(" ", strip=True).replace(label, "", 1).strip()) if label else ""
                if label in SPECS:
                    field, pattern = SPECS[label]
                    vm = pattern.match(value)
                    if not vm:
                        raise ParseError(f"{sku}: {label} {value!r} not recognised")
                    specs[field] = vm.group(1)
                elif value == "دارد":
                    features.append(re.sub(r"\s+", " ", label))
            missing = {f for f, _ in SPECS.values()} - set(specs)
            if missing:
                raise ParseError(f"{sku}: {', '.join(sorted(missing))} missing from its box")
            rial = parse_number(m.group(1).replace(",", ""))
            items.append(base_item(
                self.provider_id, raw, service_type="compute_vm", pricing_model="fixed_sku", product_family="vps",
                sku=sku, name=sku, datacenter="Asiatech", cpu_cores=parse_number(specs["cpu"]), cpu_unit="Core",
                ram_gb=parse_number(specs["ram"]), storage_gb=parse_number(specs["disk"]),
                included_traffic_gb=parse_number(specs["traffic"]), billing_period="month",
                price_toman=rial / 10, unit="plan_month", tax_included=False,
                notes=f"{specs['traffic']}GB base traffic a month (direction and the price beyond it not stated); "
                      "VAT added at the tax authority's rate (terms, clause 11), rate not stated.",
                attributes={"traffic_policy": "included_quota", "price_rial_stated": str(rial),
                            "ip_free_count": int(specs["ip_free"]), "features_fa": features,
                            "vat_added_rate_not_stated": True},
            ))
        if not items:
            raise ParseError("no AT-VPS plan boxes found")
        return items
