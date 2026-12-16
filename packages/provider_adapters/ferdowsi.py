"""Ferdowsi Cloud (ابر فردوسی): its ready cloud server plans, from the public API its price page reads.

    https://api.ferdowsi.cloud/api/v2/planning/mhd-fum1/flavors?type=DROPLET&public=True

https://ferdowsi.cloud/fa/services-price is a Next.js calculator. Its "ready packages" tab (بسته های آماده) lists
these plans for the cloud server service (سرورابری) in its only region with plans, "ایران-فردوسی" (mhd-fum1, at
Ferdowsi University in Mashhad). The API needs no key. Its amounts are in Rial: the page shows them divided by ten
as Toman (CI-1: the API's hourly 17,500 is shown as "1,750 تومان/ ساعتی"), and the page's own fee table matches
that (disk 150 Rial per GB an hour = "هارد دیسک هر ۱۰۰ گیگ ۱۵۰۰ تومان").

Billing is by the hour (terms: PAYG). The page shows the hourly price; the API also gives a monthly one, which is
the hourly price times 720. That monthly price is what is compared. A plan whose monthly price is not 720 hours of
its hourly price fails the read, so the monthly figure is always the page's hourly price for 720 hours.

What the plans state:
* one IPv4 address each ("آیپی 1 عدد" on every card; the hourly price includes the API's IP rate);
* unlimited traffic under fair use ("ترافیک اینترنت: نامحدود منصفانه" on the price page). No fair-use limit is
  stated, so none is assumed (traffic_policy fair_use with no fair_use_download_gb_per_day).

What stays unknown:
* VAT: no page or term mentions it, so tax_included is None and none is added;
* shared or dedicated CPU: the service pages say "dedicated resources" as a slogan, not a CPU term;
* disk class: the API's disk_type says "hdd" while the cloud server page says "هارد NVME", so neither is used.

Left out: the VPS plans (type=VPS: three of these sizes at the same prices, not on the price page), XPC (a VIP
plan), and the calculator's custom sizes. A reply in another shape, a plan with a discount or gift field set, or
traffic other than unlimited fails the read rather than being priced on terms that no longer hold. A switch from
Rial to Toman would move every price tenfold, which plan_sync holds as quarantined.
"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from typing import Any

from pricing_engine.models import CatalogItem

from .base import HttpAdapterMixin, ParseError, RawCatalog, base_item

RIAL_PER_TOMAN = Decimal(10)
HOURS_PER_MONTH = 720  # the API's monthly price is 720 times its hourly price
REGION = "mhd-fum1"
DATACENTER = "Ferdowsi University (Mashhad)"
PRICE_PAGE = "https://ferdowsi.cloud/fa/services-price"
MB_PER_GB = Decimal(1024)


def _dec(value: Any, what: str) -> Decimal:
    if isinstance(value, bool):
        raise ParseError(f"Ferdowsi Cloud API: {what} is not a number ({value!r})")
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ParseError(f"Ferdowsi Cloud API: {what} is not a number ({value!r})") from exc
    if not d.is_finite() or d <= 0:
        raise ParseError(f"Ferdowsi Cloud API: {what} must be positive ({value!r})")
    return d


def _plain(d: Decimal) -> Decimal:
    """Without trailing zeros, and never in exponent form (1260000, not 1.26E+6)."""
    return d.quantize(Decimal(1)) if d == d.to_integral_value() else d.normalize()


class FerdowsiAdapter(HttpAdapterMixin):
    provider_id = "ferdowsi"
    source_url = f"https://api.ferdowsi.cloud/api/v2/planning/{REGION}/flavors?type=DROPLET&public=True"
    scope = {("compute_vm", "cloud_server")}
    key_skus = {"CI-1", "CI-2"}

    def normalize_catalog(self, raw: RawCatalog) -> list[CatalogItem]:
        try:
            data = json.loads(raw.content)
        except json.JSONDecodeError as exc:
            raise ParseError(f"Ferdowsi Cloud's plans API didn't return JSON ({exc})") from exc
        plans = (data.get("data") or {}).get("plans") if isinstance(data, dict) else None
        if not isinstance(plans, list):
            raise ParseError("Ferdowsi Cloud's plans API has an unknown shape")
        if not plans:
            raise ParseError("Ferdowsi Cloud's plans API lists no plans")
        price_date = raw.fetched_at.date().isoformat()  # read live, so its prices are today's
        items = [self._item(raw, p, price_date) for p in plans]
        skus = [i.sku for i in items]
        if len(set(skus)) != len(skus):
            raise ParseError(f"Ferdowsi Cloud's plans API repeats a plan name: {skus}")
        return items

    def _item(self, raw: RawCatalog, p: Any, price_date: str) -> CatalogItem:
        if not isinstance(p, dict) or not p.get("name"):
            raise ParseError(f"Ferdowsi Cloud plan without a name: {p!r}"[:200])
        name = str(p["name"]).strip()
        if p.get("flavor_type") != "DROPLET" or p.get("region") != REGION:
            raise ParseError(f"Ferdowsi Cloud plan {name}: not a {REGION} cloud server "
                             f"({p.get('flavor_type')!r}, {p.get('region')!r})")
        if p.get("is_vip") is not False or p.get("gift") is not False or p.get("percent") is not None \
                or p.get("amount") is not None:
            raise ParseError(f"Ferdowsi Cloud plan {name}: VIP, gift or discount fields are set "
                             f"(is_vip={p.get('is_vip')!r}, gift={p.get('gift')!r}, percent={p.get('percent')!r}, "
                             f"amount={p.get('amount')!r}); a person should see what they mean before it is priced")
        bandwidth = p.get("bandwidth") or {}
        if bandwidth.get("size") != "unlimited":
            raise ParseError(f"Ferdowsi Cloud plan {name}: traffic is no longer unlimited ({bandwidth!r})")
        cpu = _dec((p.get("cpu") or {}).get("cores"), f"{name} cores")
        ram = p.get("ram") or {}
        if ram.get("unit") == "MB":
            ram_gb = _plain(_dec(ram.get("size"), f"{name} RAM") / MB_PER_GB)
        elif ram.get("unit") == "GB":
            ram_gb = _plain(_dec(ram.get("size"), f"{name} RAM"))
        else:
            raise ParseError(f"Ferdowsi Cloud plan {name}: RAM in an unknown unit ({ram!r})")
        disk = p.get("disk") or {}
        if disk.get("unit") != "GB":
            raise ParseError(f"Ferdowsi Cloud plan {name}: disk in an unknown unit ({disk!r})")
        disk_gb = _plain(_dec(disk.get("size"), f"{name} disk"))
        ratings = p.get("ratings") or {}
        hourly_rial = _dec(ratings.get("hourly"), f"{name} hourly price")
        monthly_rial = _dec(ratings.get("monthly"), f"{name} monthly price")
        if monthly_rial != hourly_rial * HOURS_PER_MONTH:
            raise ParseError(f"Ferdowsi Cloud plan {name}: the monthly price ({monthly_rial}) is not "
                             f"{HOURS_PER_MONTH} hours of the hourly price ({hourly_rial}) shown on the page")
        monthly = _plain(monthly_rial / RIAL_PER_TOMAN)
        hourly = _plain(hourly_rial / RIAL_PER_TOMAN)
        attrs: dict[str, Any] = {
            "ferdowsi_plan_id": p.get("id"),
            "flavor_generation": p.get("generation"),  # the API's plan label (gen1); not stated as hardware, so not "generation"
            "hourly_price_toman": str(hourly),
            "hours_per_month": HOURS_PER_MONTH,
            "ipv4_included": 1,  # "آیپی 1 عدد" on every plan card
            "traffic_policy": "fair_use",  # no fair-use limit is stated, so fair_use_download_gb_per_day stays unset
        }
        return base_item(
            self.provider_id, raw, service_type="compute_vm", pricing_model="fixed_sku",
            product_family="cloud_server", sku=name, name=name,
            cpu_cores=_plain(cpu), cpu_unit="vCPU", cpu_shared=None, datacenter=DATACENTER,
            ram_gb=ram_gb, storage_gb=disk_gb, billing_period="month", price_toman=monthly, unit="plan_month",
            tax_included=None, source_url=PRICE_PAGE, source_price_date=price_date,
            notes=(f"billed hourly: {hourly} Toman/hour, {HOURS_PER_MONTH} hours a month; 1 IPv4 included; "
                   "unlimited traffic under fair use, no limit stated; VAT not stated; read from the plans API "
                   "behind the price page (amounts in Rial)."),
            attributes=attrs,
        )
