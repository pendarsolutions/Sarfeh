"""A submission as catalog rows: the plans the price page and the engine read, with the provider's terms on them.

Every plan is a fixed-price plan (fixed_sku) a month. The terms the provider gave for all its plans go on each row
(traffic policy, overage rate, IPv4) or in its engine policy (which way a traffic quota counts, VAT), the same places an
adapter puts what a provider's own page says, so the engine prices them with no special case.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pricing_engine.models import CatalogItem
from provider_adapters import ADAPTERS, RawCatalog
from provider_adapters.base import base_item

FAMILY = "cloud_server"
DISK = {"ssd": "SSD", "nvme": "NVMe", "hdd": "HDD"}
CPU_SHARED = {"shared": True, "dedicated": False, "not_stated": None}
#: traffic mode -> which way a quota counts (engine policy included_traffic_direction)
DIRECTION = {"quota_download": "download", "quota_upload": "upload", "quota_total": "both", "unlimited": "unspecified"}
VAT_PERCENT = 10


def to_rows(form: dict[str, Any], plans: list[dict[str, Any]], provider_id: str, submitted_at: datetime,
            submission_id: str) -> dict[str, Any]:
    """Rows, provider record, policy and VAT rule for refresh_prices.apply_submission."""
    company, terms = form["company"], form["terms"]
    website = company["website"]
    day = submitted_at.date().isoformat()
    raw = RawCatalog(provider_id, website, submitted_at, "")
    quota = terms["traffic_mode"] != "unlimited"
    attrs: dict[str, Any] = {
        "traffic_policy": "included_quota" if quota else "unlimited",
        "ipv4_included": int(terms["ipv4_included"]),
        "submitted_on": day,
        "submission_id": submission_id,
    }
    if quota and terms.get("overage_toman_per_gb") is not None:
        attrs["overage_toman_per_gb"] = terms["overage_toman_per_gb"]
    if terms.get("ipv4_extra_toman") is not None:
        attrs["ipv4_extra_toman"] = terms["ipv4_extra_toman"]
    items: list[CatalogItem] = []
    for p in plans:
        items.append(base_item(
            provider_id, raw, service_type="compute_vm", pricing_model="fixed_sku", product_family=FAMILY,
            sku=p["name"], name=p["name"], cpu_cores=Decimal(p["vcpu"]), cpu_unit="vCPU",
            cpu_shared=CPU_SHARED[terms["cpu"]], ram_gb=Decimal(p["ram_gb"]), storage_gb=Decimal(p["disk_gb"]),
            storage_type=DISK.get(p.get("disk_type") or ""),
            included_traffic_gb=Decimal(p["traffic_gb"]) if quota and p.get("traffic_gb") is not None else None,
            datacenter=p.get("datacenter"), billing_period="month", price_toman=Decimal(p["monthly_toman"]),
            unit="plan_month", tax_included=bool(terms["vat_included"]), source_url=p.get("order_url") or website,
            source_price_date=day, confidence="medium",
            notes=f"Submitted by the provider to Sarfeh on {day} (request {submission_id}).",
            attributes={**attrs, **({"order_url": p["order_url"]} if p.get("order_url") else {})},
        ))
    policy: dict[str, Any] = {
        "strategy": "fixed_sku",
        "exact_eligible": True,
        "source": "submission",
        "submitted_on": day,
        "included_traffic_direction": DIRECTION[terms["traffic_mode"]],
        "overage_price_known": attrs.get("overage_toman_per_gb") is not None,
        "ipv4_included": "stated_in_catalog",
        "tax_rule": None if terms["vat_included"] else f"{provider_id}-vat",
    }
    if terms["traffic_mode"] == "quota_upload":
        policy["outbound_traffic"] = "free"
    rules = [] if terms["vat_included"] else [{
        "rule_id": f"{provider_id}-vat", "provider_id": provider_id, "scope": "invoice", "rule_type": "tax",
        "status": "active", "logic": {"vat_percent": VAT_PERCENT}, "source_url": website, "retrieved_at": day,
        "notes": "The provider said its submitted prices exclude VAT.",
    }]
    provider = {
        "provider_id": provider_id, "name_en": company["name_en"], "name_fa": company["name_fa"], "website": website,
        "official_pricing_url": website, "country": "IR", "provider_type": ["cloud_vps"], "pricing_model": "fixed_sku",
        "public_catalog_quality": "provider_submitted", "api_status": "not_applicable",
        "integration_strategy": "prices submitted by the provider on Sarfeh's submission page (apps/submit)",
    }
    return {"items": items, "provider": provider, "policy": policy, "billing_rules": rules, "source_url": website}


def diff(plans: list[dict[str, Any]], current: list[CatalogItem], provider_id: str, exists: bool) -> dict[str, Any]:
    """The submission's plans against the provider's rows on the page now, by plan name."""
    now = {(i.sku or i.name): i for i in current}
    new, changed, unchanged = [], [], 0
    for p in plans:
        old = now.get(p["name"])
        if old is None:
            new.append(p["name"])
            continue
        price = Decimal(p["monthly_toman"])
        if old.price_toman is not None and old.price_toman != price:
            pct = (price - old.price_toman) / old.price_toman * 100
            changed.append({"name": p["name"], "old_toman": format(old.price_toman.normalize(), "f"),
                            "new_toman": format(price.normalize(), "f"), "percent": f"{pct:.1f}"})
        else:
            unchanged += 1
    names = {p["name"] for p in plans}
    removed = sorted(k for k in now if k not in names)
    return {"provider_id": provider_id, "exists": exists, "read_automatically": provider_id in ADAPTERS,
            "unchanged": unchanged, "new": new, "removed": removed, "changed": changed}
