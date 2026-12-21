"""Sepehr Sabz (دیتاسنتر سپهر سبز, sepehrsabz.ir) adapter - reads the Iran VPS plans of its store.

Sepehr Sabz asked to be listed. Its store (server.sepehrsabz.ir/store/, its billing system's order pages) sells the
same six VPS plans over three uplinks, each its own page: TIC («زیرساخت»), Asiatech and Respina. Every plan card gives
cores, RAM, disk, port, 50 GB of traffic, a 30-day service period and a price in Rial («شروع از … ریال ماهانه»).

Every plan comes with 10 GB of disk (20 on two of them): more is bought on the order form, on a slider («فضای دیسک
اضافه») whose price is on no page. So the reader does what a visitor does: it opens one plan's order form in each
family and asks the form for its summary with PROBE_GB of extra disk. That summary gives the price of the extra disk,
the VAT rate the store adds, that the plan's IPv4 costs nothing, and the plan's own price again, which must equal the
card's. The slider has no unit written beside it; the plan's disk is in GB, and the slider is read as GB.

Stated by Sepehr Sabz in writing on 2026-12-21: VAT is added at payment, a VPS's resources are all shared, the
service has an IP, and each VPS has 50 GB of traffic, with more bought at 910,000 Toman a terabyte. The store shows
the VAT, the IP and the 50 GB too. Shared resources are recorded on its word (cpu_shared); the terabyte price is
kept as it was said and never applied, since it is a price for a terabyte, not a rate per GB.

Left out: the download VPS (a different product), the «ویژه» and GPU servers, dedicated servers and the Netherlands
VPS. Which direction the 50 GB counts and the datacenter aren't stated and stay unset.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
from bs4 import BeautifulSoup

from pricing_engine.models import CatalogItem

from .base import (
    USER_AGENT,
    AdapterHealth,
    ParseError,
    RawCatalog,
    base_item,
    to_ascii_digits,
)

STORE = "https://server.sepehrsabz.ir"
#: store page -> (product family, the uplink as the store names it, in English)
FAMILIES = {"vps-tic": ("vps_tic", "TIC"), "vps-asiatech": ("vps_asiatech", "Asiatech"),
            "vps-respina": ("vps_respina", "Respina")}
#: the uplink in the store's words; kept on the row, not as its cluster: the three families are one offer on the
#: price page, and a service level named after another provider there would mislead
UPLINK_FA = {"vps-tic": "آپلینک زیرساخت", "vps-asiatech": "آپلینک آسیاتک", "vps-respina": "آپلینک رسپینا"}
PROBE_GB = 10  # extra disk the order form is asked about
STATED_ON = "2026-12-21"  # the day Sepehr Sabz wrote its terms to us
EXTRA_TRAFFIC_TOMAN_PER_TB = "910000"
#: every feature a plan card may carry; one this reader doesn't know fails the read
FEATURES = {"CPU": "cpu", "Ram": "ram", "DISK": "disk", "Network": "port", "Traffic": "traffic", "IPV6": "ipv6",
            "امکان خرید حجم اضافه": "more", "تمدید سرویس": "renew", "مدت زمان سرویس": "period"}
DISK_LABEL, IP_LABEL, VAT_LABEL = "فضای دیسک اضافه", "کانفیگ IP", "مالیات بر ارزش افزوده"
RIAL = re.compile(r"^([\d,]+)\s*ریال$")


def _text(node: Any) -> str:
    return re.sub(r"\s+", " ", to_ascii_digits(node.get_text(" ", strip=True))).strip()


def _rial(text: str, what: str) -> Decimal:
    m = RIAL.match(text)
    if not m:
        raise ParseError(f"{what}: {text!r} is not an amount in Rial")
    return Decimal(m.group(1).replace(",", ""))


def _toman(rial: Decimal, what: str) -> Decimal:
    if rial % 10:
        raise ParseError(f"{what}: {rial} Rial is not a whole number of Toman")
    return rial / 10


def _match(pattern: str, text: str, what: str, plan: str) -> str:
    m = re.fullmatch(pattern, text, re.I)
    if not m:
        raise ParseError(f"{plan}: {what} {text!r} not recognised")
    return m.group(1)


def plan_cards(page: str, slug: str) -> list[dict[str, Any]]:
    """The plans on one store page, as written: name, order link, features and the monthly price in Rial."""
    soup = BeautifulSoup(page, "lxml")
    cards = soup.select("div.product[id^=product]")
    if not cards:
        raise ParseError(f"{slug}: no plan cards on the page")
    out = []
    for card in cards:
        pid = card["id"].removeprefix("product")
        name_el = card.select_one(f"#product{pid}-name")
        link = card.select_one("a.btn-order-now")
        price_el = card.select_one(f"#product{pid}-price")
        if name_el is None or link is None or price_el is None:
            raise ParseError(f"{slug}: plan card {pid} lacks a name, an order link or a price")
        name = _text(name_el)
        href = link.get("href", "")
        if not href.startswith(f"/store/{slug}/"):
            raise ParseError(f"{slug} {name}: order link {href!r} is not in this store page")
        feats: dict[str, str] = {}
        for li in card.select("ul.ul-products li"):
            key, value = li.select_one(".feature-key"), li.select_one(".feature-value")
            if key is None or value is None:
                raise ParseError(f"{slug} {name}: a feature without a name or a value")
            k = _text(key)
            if k not in FEATURES:
                raise ParseError(f"{slug} {name}: unknown feature {k!r}")
            feats[FEATURES[k]] = _text(value)
        price = _text(price_el)
        m = re.fullmatch(r"شروع از ([\d,]+ ریال) ماهانه", price)
        if not m:
            raise ParseError(f"{slug} {name}: price {price!r} is not «شروع از … ریال ماهانه»")
        out.append({"pid": int(pid), "name": name, "href": href, "features": feats,
                    "rial": _rial(m.group(1), f"{slug} {name} price")})
    return out


def order_fields(form_page: str, extra_gb: int) -> dict[str, str]:
    """What the order form posts to work out its summary, with the extra-disk slider at extra_gb and every other
    choice left as the form has it."""
    soup = BeautifulSoup(form_page, "lxml")
    form = soup.select_one("form#frmConfigureProduct")
    if form is None:
        raise ParseError("no order form (frmConfigureProduct) on the plan's order page")
    fields: dict[str, str] = {}
    for el in form.select("input[name], select[name]"):
        name = el["name"]
        if el.name == "select":
            chosen = el.select_one("option[selected]") or el.select_one("option")
            fields[name] = chosen.get("value", "") if chosen else ""
        elif el.get("type") not in ("password", "checkbox", "radio", "submit", "button"):
            fields[name] = el.get("value", "")
    label = next((lb for lb in form.select("label[for]") if _text(lb) == DISK_LABEL), None)
    slider = form.select_one(f"input#{label['for']}") if label else None
    if slider is None:
        raise ParseError(f"the order form has no «{DISK_LABEL}» slider")
    fields[slider["name"]] = str(extra_gb)
    fields.update({"ajax": "1", "a": "confproduct", "calctotal": "true"})
    return fields


def slider_max(form_page: str) -> int:
    """The most extra disk the order form's slider goes to."""
    soup = BeautifulSoup(form_page, "lxml")
    label = next((lb for lb in soup.select("label[for]") if _text(lb) == DISK_LABEL), None)
    if label is None:
        raise ParseError(f"the order form has no «{DISK_LABEL}» slider")
    m = re.search(r'jQuery\("#' + re.escape(label["for"]) + r'"\)\.ionRangeSlider\(\{\s*min:\s*0,\s*max:\s*(\d+),',
                  form_page)
    if not m:
        raise ParseError(f"the «{DISK_LABEL}» slider's range is not readable")
    return int(m.group(1))


def order_summary(summary: str) -> dict[str, Any]:
    """The order form's summary: the plan and its price, the extra disk asked for and its price, what the IPv4 costs
    and the VAT rate."""
    soup = BeautifulSoup(summary, "lxml")
    name = soup.select_one(".product-name")
    rows = [(_text(left), _text(right)) for row in soup.select("div.clearfix")
            if (left := row.select_one(".float-left")) is not None and (right := row.select_one(".float-right")) is not None]
    if name is None or not rows:
        raise ParseError("the order summary is not readable")
    plan = _text(name)
    out: dict[str, Any] = {"plan": plan}
    for left, right in rows:
        left = left.lstrip("» ").strip()
        if left == plan:
            out["plan_rial"] = _rial(right, "summary plan price")
        elif left.startswith(DISK_LABEL + ":"):
            out["extra_gb"] = int(_match(r"(\d+)", left.split(":", 1)[1].strip(), "extra disk amount", plan))
            out["extra_rial"] = _rial(right, "summary extra disk price")
        elif left.startswith(IP_LABEL + ":"):
            out["ip_choice"] = left.split(":", 1)[1].strip()
            out["ip_rial"] = _rial(right, "summary IP price")
        elif left.startswith(VAT_LABEL):
            out["vat_percent"] = Decimal(_match(r".*@ (\d+(?:\.\d+)?)%:", left, "VAT rate", plan))
        elif left == "هزینه ستاپ:":
            out["setup_rial"] = _rial(right, "summary setup fee")
    missing = {"plan_rial", "extra_gb", "extra_rial", "ip_choice", "ip_rial", "vat_percent", "setup_rial"} - set(out)
    if missing:
        raise ParseError(f"the order summary lacks: {', '.join(sorted(missing))}")
    return out


class SepehrSabzAdapter:
    provider_id = "sepehrsabz"
    source_url = f"{STORE}/store/vps-tic"
    scope = {("compute_vm", family) for family, _ in FAMILIES.values()}
    key_skus = {"vps-tic/jump", "vps-asiatech/max"}
    timeout_s: float = 30.0

    async def fetch_catalog(self) -> RawCatalog:
        """Each family's store page, then its first plan's order form and that form's summary with PROBE_GB of extra
        disk. A fresh session for each family, as a visitor's would be, so the form is always the cart's first item."""
        pages: dict[str, str] = {}
        orders: dict[str, dict[str, str]] = {}
        status = 200
        headers = {"User-Agent": USER_AGENT, "Accept-Language": "fa,en"}
        for slug in FAMILIES:
            async with httpx.AsyncClient(follow_redirects=True, timeout=self.timeout_s, headers=headers) as client:
                page = await client.get(f"{STORE}/store/{slug}")
                pages[slug] = page.text
                if page.status_code != 200:
                    status = page.status_code
                    continue
                try:
                    href = plan_cards(page.text, slug)[0]["href"]
                    form = await client.get(STORE + href)
                    summary = await client.post(f"{STORE}/cart.php", data=order_fields(form.text, PROBE_GB),
                                                headers={"X-Requested-With": "XMLHttpRequest"})
                except ParseError:
                    continue  # normalize_catalog reads the same page and says what is wrong with it
                orders[slug] = {"href": href, "form": form.text, "summary": summary.text}
        content = json.dumps({"pages": pages, "orders": orders}, ensure_ascii=False)
        return RawCatalog(provider_id=self.provider_id, source_url=self.source_url, fetched_at=datetime.now(UTC),
                          content=content, status_code=status, content_type="application/json")

    def normalize_catalog(self, raw: RawCatalog) -> list[CatalogItem]:
        try:
            packed = json.loads(raw.content)
            pages, orders = packed["pages"], packed["orders"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ParseError(f"the saved store pages are not readable: {exc}") from exc
        items: list[CatalogItem] = []
        for slug, (family, uplink) in FAMILIES.items():
            if slug not in pages:
                raise ParseError(f"{slug}: the store page is missing")
            cards = plan_cards(pages[slug], slug)
            if slug not in orders:
                raise ParseError(f"{slug}: the order form's summary is missing, so the extra disk has no price")
            order = orders[slug]
            asked = next((c for c in cards if c["href"] == order["href"]), None)
            got = order_summary(order["summary"])
            if asked is None or got["plan"] != asked["name"] or got["plan_rial"] != asked["rial"]:
                raise ParseError(f"{slug}: the order form's plan and price ({got['plan']}, {got['plan_rial']}) are not "
                                 "the plan card's")
            if got["extra_gb"] != PROBE_GB or got["extra_rial"] <= 0 or got["extra_rial"] % PROBE_GB:
                raise ParseError(f"{slug}: {got['extra_gb']} GB of extra disk at {got['extra_rial']} Rial is not a "
                                 "price per GB")
            if got["ip_choice"] != "IPv4" or got["ip_rial"] != 0 or got["setup_rial"] != 0:
                raise ParseError(f"{slug}: the order form no longer gives an IPv4 and the setup at no cost")
            if got["vat_percent"] != 10:
                raise ParseError(f"{slug}: the store adds {got['vat_percent']}% VAT, not the 10% in its tax rule")
            per_gb = _toman(got["extra_rial"] / PROBE_GB, f"{slug} extra disk per GB")
            most = slider_max(order["form"])
            for c in cards:
                f, plan = c["features"], f"{slug} {c['name']}"
                missing = set(FEATURES.values()) - set(f)
                if missing:
                    raise ParseError(f"{plan}: features missing: {', '.join(sorted(missing))}")
                if f["ipv6"] != "انتخابی" or f["more"] != "دارد" or f["renew"] != "دارد":
                    raise ParseError(f"{plan}: IPv6, extra space or renewal is no longer as it was read")
                days = int(_match(r"(\d+)\s*روز", f["period"], "service period", plan))
                if days != 30:
                    raise ParseError(f"{plan}: the service period is {days} days, not 30")
                traffic = _match(r"(\d+)\s*GB", f["traffic"], "traffic", plan)
                sku = c["href"].removeprefix("/store/")
                items.append(base_item(
                    self.provider_id, raw, service_type="compute_vm", pricing_model="fixed_sku",
                    product_family=family, sku=sku, name=c["name"],
                    cpu_cores=Decimal(_match(r"(\d+)\s*Core", f["cpu"], "CPU", plan)), cpu_unit="Core",
                    cpu_shared=True, ram_gb=Decimal(_match(r"(\d+)\s*GB", f["ram"], "RAM", plan)),
                    storage_gb=Decimal(_match(r"(\d+)\s*GB SSD", f["disk"], "disk", plan)),
                    included_traffic_gb=Decimal(traffic), billing_period="30_days",
                    price_toman=_toman(c["rial"], f"{plan} price"), unit="plan_30_days", tax_included=False,
                    source_url=f"{STORE}/store/{slug}", source_price_date=raw.fetched_at.date().isoformat(),
                    notes=f"{traffic}GB of traffic for the 30 days (direction not stated); more disk at {per_gb} "
                          f"Toman/GB (order form, up to {most}); one IPv4 at no cost; invoices add 10% VAT; shared "
                          f"resources and 910,000 Toman/TB of extra traffic as Sepehr Sabz stated ({STATED_ON}).",
                    attributes={
                        "disk_class": "ssd", "traffic_policy": "included_quota", "ipv4_included": 1,
                        "extra_disk_toman_per_gb": str(per_gb), "extra_disk_max_gb": most,
                        "extra_traffic_toman_per_tb": EXTRA_TRAFFIC_TOMAN_PER_TB,
                        "uplink": uplink, "uplink_fa": UPLINK_FA[slug], "port": f["port"], "ipv6": "optional",
                        "whmcs_pid": c["pid"], "order_url": STORE + c["href"],
                        "terms_stated_on": STATED_ON, "terms_stated_topics": ["traffic", "ip", "cpu", "tax"],
                    },
                ))
        return items

    async def healthcheck(self) -> AdapterHealth:
        try:
            items = self.normalize_catalog(await self.fetch_catalog())
            return AdapterHealth(self.provider_id, bool(items), f"{len(items)} items parsed")
        except Exception as exc:  # noqa: BLE001 - health reports any failure
            return AdapterHealth(self.provider_id, False, f"{type(exc).__name__}: {exc}")
