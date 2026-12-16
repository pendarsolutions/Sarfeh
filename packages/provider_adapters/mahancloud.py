"""Mahan Cloud (ابر ماهان, cloud.mahannet.ir) adapter - reads the price table of its Iran VPS page.

The page https://cloud.mahannet.ir/vps/iran/ has one price table («تعرفه ها و قیمت سرور مجازی»): plan name, traffic,
CPU, RAM, disk, and the price for 1, 3 and 6 months, in Toman, in the page's plain HTML. Columns are found by their
header. The monthly price is compared; the 3- and 6-month prices are kept as attributes, never applied.

On 2026-12-16 the homepage showed the 2-core / 2 GB / 20 GB plan at 662,000 Toman in its desktop slider and 622,000
in its mobile one. This table says 622,000, and its 3- and 6-month prices agree (each plan's 3-month price is about
30,000 under three months), so 662,000 was a typing slip in the hand-made slider. The table is the source.

The page states no VAT, no traffic direction (the traffic column is a monthly amount), no price beyond it, no
datacenter and not whether CPUs are shared: those stay unset. Its FAQ says every server comes with a fixed IP, without
saying IPv4 or how many, so no IPv4 count is recorded either.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from pricing_engine.models import CatalogItem

from .base import HttpAdapterMixin, ParseError, RawCatalog, base_item, parse_number, to_ascii_digits

COLUMNS = {"نام بسته": "plan", "ترافیک": "traffic", "CPU": "cpu", "Ram": "ram", "دیسک": "disk",
           "قیمت 1 ماهه": "month", "قیمت 3 ماهه": "3month", "قیمت 6 ماهه": "6month"}
GB = re.compile(r"^(\d+(?:\.\d+)?)\s*GB$", re.I)
CORE = re.compile(r"^(\d+)\s*Core$", re.I)
DISK = re.compile(r"^SSD\s*(\d+)\s*GB$", re.I)
TOMAN = re.compile(r"^([\d,]+)\s*تومان$")


def _match(pattern: re.Pattern, text: str, what: str, plan: str) -> str:
    m = pattern.match(to_ascii_digits(text).strip())
    if not m:
        raise ParseError(f"{plan}: {what} {text!r} not recognised")
    return m.group(1)


class MahanCloudAdapter(HttpAdapterMixin):
    provider_id = "mahancloud"
    source_url = "https://cloud.mahannet.ir/vps/iran/"
    scope = {("compute_vm", "iran_vps")}
    key_skus = {"SSD20-2-2-100", "SSD60-8-4-200"}

    def normalize_catalog(self, raw: RawCatalog) -> list[CatalogItem]:
        soup = BeautifulSoup(raw.content, "lxml")
        table = next((t for t in soup.select("table")
                      if (first := t.select_one("tr")) and "نام بسته" in first.get_text()), None)
        if table is None:
            raise ParseError("no price table (a header row starting «نام بسته») found")
        rows = table.select("tr")
        headers = [c.get_text(" ", strip=True) for c in rows[0].select("th,td")]
        col = {}
        for i, h in enumerate(headers):
            if h in COLUMNS:
                col[COLUMNS[h]] = i
            elif h:
                raise ParseError(f"unknown column {h!r} in the price table")
        missing = set(COLUMNS.values()) - set(col)
        if missing:
            raise ParseError(f"price table columns missing: {', '.join(sorted(missing))}")
        items: list[CatalogItem] = []
        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.select("th,td")]
            if not any(cells):
                continue
            plan = cells[col["plan"]]
            if not plan:
                raise ParseError("a plan row without a name")
            traffic = _match(GB, cells[col["traffic"]], "traffic", plan)
            prices = {k: parse_number(_match(TOMAN, cells[col[k]], f"{k} price", plan).replace(",", ""))
                      for k in ("month", "3month", "6month")}
            items.append(base_item(
                self.provider_id, raw, service_type="compute_vm", pricing_model="fixed_sku", product_family="iran_vps",
                sku=plan, name=plan, cpu_cores=parse_number(_match(CORE, cells[col["cpu"]], "CPU", plan)),
                cpu_unit="Core", ram_gb=parse_number(_match(GB, cells[col["ram"]], "RAM", plan)),
                storage_gb=parse_number(_match(DISK, cells[col["disk"]], "disk", plan)),
                included_traffic_gb=parse_number(traffic), billing_period="month", price_toman=prices["month"],
                unit="plan_month",
                notes=f"{traffic}GB of traffic a month (direction not stated); price beyond it, VAT, datacenter and "
                      "shared or dedicated CPU not stated.",
                attributes={"disk_class": "ssd", "traffic_policy": "included_quota",
                            "term_prices_toman": {k: str(v) for k, v in prices.items()},
                            "fixed_ip_stated": True},
            ))
        if not items:
            raise ParseError("price table has no plans")
        return items
