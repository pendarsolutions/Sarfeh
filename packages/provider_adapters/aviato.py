"""Aviato: its cloud server plans, from the public plans API Aviato pointed us to.

    https://aviato.ir/api/v1/plans    (documented at https://aviato.ir/api-docs/plans)

Aviato asked to be listed and gave us this API. It needs no key, its amounts are in Rial, and it holds the same plans
as https://aviato.ir/pricing. Billing is by the hour (the monthly price over 730 hours); the monthly price is what is
compared. The API's prices are base prices before tax; Aviato states no tax rate, so none is added.

Traffic: each plan includes a monthly quota of traffic entering the server (the API's direction "ingress", Sarfeh's
"upload"), counted in GiB; traffic leaving the server has no volume charge, as aviato.ir/pricing states. Beyond the
quota, the API's per-GiB rate applies, and the engine prices it at that rate. The quota resets on the first of each
Gregorian month, Tehran time.

The API's ip_count is the IPv4 addresses that come with a plan (ipv4_included). What the API doesn't carry, Aviato
stated in writing to Pendar on 2026-12-14 (TERMS), for all its plans, and every row carries it with
`terms_stated_on`, so the page can say where it comes from:
* the servers are in Aviato's own datacenter in Kerman, powered by solar panels, a generator and three-phase city
  power, with bandwidth through Pishgaman and a direct link to the national infrastructure company;
* CPUs are shared: each server has its plan's vCPUs on the host's physical CPU;
* disks are SAS SSD or NVMe, depending on the host server, all in RAID;
* VAT is 10%, but for now it isn't charged to individual accounts: the price shown is the price paid, unless the
  customer asks for VAT to be added. So no tax line is added; the page says when VAT applies.

The RouterOS plan is in the API but not on the pricing page: a router image, not a server, so
it is left out. A reply in another currency, with another traffic direction or unit, or a plan without its numbers,
fails the read rather than being priced on terms that no longer hold.
"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from typing import Any

from pricing_engine.models import CatalogItem

from .base import HttpAdapterMixin, ParseError, RawCatalog, base_item

RIAL_PER_TOMAN = Decimal(10)
GIB = 1024**3
#: Aviato's terms that its plans API doesn't carry: stated by Aviato in writing on this date
TERMS_STATED_ON = "2026-12-14"
DATACENTER = "Aviato (Kerman)"
CPU_SHARED = True  # "each server has its plan's vCPUs, run on the host's shared physical CPU"
TERMS = {
    "disk_class": "ssd_or_nvme",  # SAS SSD or NVMe, depending on the host server
    "disk_raid": True,
    "vat_percent_on_request": 10,  # not charged to individual accounts for now, unless the customer asks
    "terms_stated_on": TERMS_STATED_ON,
    "terms_stated_topics": ["ip", "cpu", "disk", "datacenter", "tax"],
}
#: plans in the API that are not servers (absent from aviato.ir/pricing)
NOT_SERVERS = {"routeros"}


def _dec(value: Any, what: str, *, positive: bool = True) -> Decimal:
    if isinstance(value, bool):
        raise ParseError(f"Aviato plans API: {what} is not a number ({value!r})")
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ParseError(f"Aviato plans API: {what} is not a number ({value!r})") from exc
    if not d.is_finite() or d < 0 or (positive and d == 0):
        raise ParseError(f"Aviato plans API: {what} must be positive ({value!r})")
    return d


def _plain(d: Decimal) -> Decimal:
    """Without trailing zeros, and never in exponent form (960000, not 9.6E+5)."""
    return d.quantize(Decimal(1)) if d == d.to_integral_value() else d.normalize()


def _toman(rial: Any, what: str) -> Decimal:
    return _plain(_dec(rial, what) / RIAL_PER_TOMAN)


class AviatoAdapter(HttpAdapterMixin):
    provider_id = "aviato"
    source_url = "https://aviato.ir/api/v1/plans"
    scope = {("compute_vm", "general_purpose")}
    key_skus = {"Starter", "Growth", "Scale", "Enterprise"}

    def normalize_catalog(self, raw: RawCatalog) -> list[CatalogItem]:
        try:
            data = json.loads(raw.content)
        except json.JSONDecodeError as exc:
            raise ParseError(f"Aviato's plans API didn't return JSON ({exc})") from exc
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise ParseError("Aviato's plans API has an unknown shape")
        currency = (data.get("meta") or {}).get("currency")
        if currency != "IRR":
            raise ParseError(f"Aviato's plans API is not in Rial ({currency!r})")
        plans = [p for p in data["data"] if p.get("slug") not in NOT_SERVERS]
        if not plans:
            raise ParseError("Aviato's plans API lists no plans")
        # the API is read live, so its prices are today's
        price_date = raw.fetched_at.date().isoformat()

        items = []
        for p in plans:
            name = p.get("name")
            if not name:
                raise ParseError(f"Aviato plan without a name: {p.get('id')}")
            monthly = _toman(p.get("monthly_price"), f"{name} monthly price")
            traffic = self._traffic(name, p.get("network"))
            ips = p.get("ip_count")
            if not isinstance(ips, int) or isinstance(ips, bool) or ips < 0:
                raise ParseError(f"Aviato plan {name}: IP count is not a whole number ({ips!r})")
            attrs: dict[str, Any] = {
                "aviato_plan_id": p.get("id"),
                "slug": p.get("slug"),
                "description_fa": p.get("description"),
                "hourly_price_toman": str(_toman(p.get("hourly_price"), f"{name} hourly price")),
                "ipv4_included": ips,
                **traffic["attrs"],
                **TERMS,
            }
            if p.get("stopped_monthly_price") is not None:
                attrs["stopped_monthly_toman"] = str(_toman(p["stopped_monthly_price"], f"{name} stopped price"))
            quota = traffic["quota_gib"]
            items.append(base_item(
                self.provider_id, raw, service_type="compute_vm", pricing_model="fixed_sku",
                product_family="general_purpose", sku=name, name=name,
                cpu_cores=_dec(p.get("cpu_cores"), f"{name} vCPU"), cpu_unit="vCPU", cpu_shared=CPU_SHARED,
                datacenter=DATACENTER,
                ram_gb=_dec(p.get("ram_gb"), f"{name} RAM"), storage_gb=_dec(p.get("disk_gb"), f"{name} disk"),
                included_traffic_gb=quota, billing_period="month", price_toman=monthly, unit="plan_month",
                tax_included=False, source_price_date=price_date,
                notes=(f"inbound {quota}GiB/month included, outbound free; beyond the quota "
                       f"{attrs['overage_toman_per_gb']} Toman/GiB; billed hourly; VAT 10% not charged to individual accounts "
                       f"unless asked (Aviato, {TERMS_STATED_ON})."),
                attributes=attrs,
            ))
        return items

    @staticmethod
    def _traffic(name: str, net: Any) -> dict[str, Any]:
        """A plan's quota and over-quota rate, checked against the terms the engine prices Aviato with."""
        if not isinstance(net, dict):
            raise ParseError(f"Aviato plan {name} states no traffic terms")
        if net.get("direction") != "ingress":
            raise ParseError(f"Aviato plan {name}: traffic terms changed (direction {net.get('direction')!r}); "
                             "engine_policy needs updating")
        if net.get("price_unit_bytes") != GIB:
            raise ParseError(f"Aviato plan {name}: traffic is no longer priced per GiB ({net.get('price_unit_bytes')!r})")
        included = _dec(net.get("included_bytes"), f"{name} traffic quota")
        return {
            "quota_gib": _plain(included / GIB),
            "attrs": {
                "overage_toman_per_gb": str(_toman(net.get("price_per_unit"), f"{name} overage rate")),
                "traffic_unit": "GiB",
                "traffic_quota_timezone": net.get("timezone"),
            },
        }
