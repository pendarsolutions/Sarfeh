"""PaastaCloud (پاستاکلود): the app plans and disk rates of its container platform (PaaS), from its pricing page.

    https://paasta.cloud/pricing

PaastaCloud runs customers' apps as containers: there is no server to log in to as root and no public IP of the
app's own. A plan sets each app instance's CPU (in thousandths of a core, "250m") and memory (MiB); persistent disk
is bought apart, per GiB, at the rate of the region the app runs in. These rows are `paas`, never compared with
cloud servers.

The page is a Next.js page whose data is in its server-rendered payload (`self.__next_f.push`). robots.txt allows
/pricing and disallows /api/, so only the page is read. Three parts of it are used, and they must agree:
* the calculator's data (`{"plans": [...], "clusters": [...], "storage": [...]}`): each plan's CPU, memory, monthly
  and hourly price; the regions; each region's disk classes and their monthly price per GiB;
* each plan card's price widget (`"product":"service"`): the monthly price for 1, 3, 6 and 12 months and the hourly
  price. The 1-month price must equal the calculator's, and so must the hourly one;
* each plan card's facts: CPU, memory, network speed ("سرعت شبکه") and traffic alert threshold ("آستانه هشدار
  ترافیک", a number of GiB or "ندارد"). CPU and memory must match a plan of the calculator.

What the page states and the rows keep:
* billing monthly (prepaid) or by the hour (PAYG, at least one hour, charged before each hour starts). The monthly
  price is compared; the hourly one is kept (`hourly_price_toman`), as are the 3/6/12-month prices
  (`term_prices_toman`, the 12-month one is ten months' price: "دو ماه رایگان");
* traffic has no charge: "آستانهٔ ترافیک فقط برای هشدار مصرف است و هزینهٔ جداگانه ایجاد نمی‌کند"
  (`traffic_charged: false`; the threshold is kept as `traffic_alert_gib`, or None where the card says "ندارد");
* each plan's network speed (`network_mbps`), from its card;
* the plan prices are the same in every region (the calculator's plans carry no region); disk prices differ, and are
  read for each region with the disk's own minimum and maximum size.

What stays unknown: VAT (no page states whether the prices include it), shared or dedicated CPU, the disk's hardware.

A page without the calculator's data, a plan whose card or price widget is missing or disagrees, a plan or disk
without its numbers, or a region a disk names but the page doesn't list, fails the read.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any

from pricing_engine.models import CatalogItem

from .base import HttpAdapterMixin, ParseError, RawCatalog, base_item, to_ascii_digits

PAGE = "https://paasta.cloud/pricing"
MIB_PER_GIB = Decimal(1024)
MILLI = Decimal(1000)
TERMS_MONTHS = ("1", "3", "6", "12")
# the regions as the page names them; an unknown one is read with its own name and no country
REGION_COUNTRY = {"تهران": ("IR", "Tehran"), "ایران": ("IR", "Iran"), "اروپا": (None, "Europe")}
FACT_LABELS = {"پردازنده": "cpu", "حافظه": "memory", "سرعت شبکه": "network", "آستانه هشدار ترافیک": "traffic_alert"}
FACT = re.compile(r'"(پردازنده|حافظه|سرعت شبکه|آستانه هشدار ترافیک)",\["\$","bdi",null,\{"dir":"ltr","children":"([^"]*)"\}\]')


ROW = re.compile(r"([0-9a-f]+):(\[.*)")
LATER = re.compile(r'"\$L([0-9a-f]+)"')
SAME_AS = re.compile(r'"\$([0-9a-f]+):([A-Za-z0-9_:]+)"')


def flight_text(page: str) -> str:
    """The page's server-rendered payload: every `self.__next_f.push([1, "..."])` string, joined, with each piece
    the page sends later put back where it belongs.

    The payload is rows, `id:value`, one a line. Where Next.js streams part of the page later, the place holds
    `"$L<id>"` and the part is the row with that id. Which parts are sent later changes from one build of the page to
    the next: on 2026-12-25 one card's traffic alert moved to a row of its own, and the card read as if it had none.
    So every such row that is an element (`[...]`; a component's code is `I[...]` and stays) goes back into its
    place, and is left out as a row, so nothing is read twice.

    A value the page has already sent is not sent again either: its place holds `"$<id>:props:plan:prices"`, the
    path to it inside that row's element. Those are filled in too; one that can't be followed stays as it is, and
    whoever reads it fails on it.
    """
    parts = []
    for chunk in re.findall(r"self\.__next_f\.push\((\[[\s\S]*?\])\)</script>", page):
        try:
            data = json.loads(chunk)
        except json.JSONDecodeError:
            continue
        if len(data) > 1 and isinstance(data[1], str):
            parts.append(data[1])
    lines = "".join(parts).split("\n")
    rows = {m.group(1): m.group(2) for m in map(ROW.fullmatch, lines) if m}
    placed: set[str] = set()

    def whole(value: str, inside: tuple[str, ...]) -> str:
        def put(m: re.Match[str]) -> str:
            rid = m.group(1)
            if rid not in rows or rid in inside:  # not an element's row, or a row that names itself
                return m.group(0)
            placed.add(rid)
            return whole(rows[rid], inside + (rid,))

        def same(m: re.Match[str]) -> str:
            try:
                at: Any = json.loads(rows[m.group(1)])
                for key in m.group(2).split(":"):
                    # an element is ["$", type, key, props]
                    at = at[3] if key == "props" and isinstance(at, list) else at[key]
            except (KeyError, IndexError, TypeError, json.JSONDecodeError):
                return m.group(0)
            return json.dumps(at, ensure_ascii=False, separators=(",", ":"))
        return SAME_AS.sub(same, LATER.sub(put, value))

    out = []
    for line in lines:
        m = ROW.fullmatch(line)
        out.append((m.group(1), whole(m.group(2), (m.group(1),))) if m else (None, whole(line, ())))
    return "\n".join(f"{rid}:{text}" if rid else text for rid, text in out if rid not in placed)


def _object_at(text: str, start: int) -> Any:
    """The JSON object that starts at text[start] (a '{'), parsed."""
    depth, in_str, esc = 0, False, False
    for j in range(start, len(text)):
        c = text[j]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:j + 1])
                except json.JSONDecodeError as exc:
                    raise ParseError(f"PaastaCloud's pricing data isn't readable JSON ({exc})") from exc
    raise ParseError("PaastaCloud's pricing data is cut off")


def _int(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ParseError(f"PaastaCloud: {what} is not a positive whole number ({value!r})")
    return value


def _amount(text: str, unit: str, what: str) -> Decimal:
    """'۲٬۰۰۰m' with unit 'm' -> 2000."""
    t = to_ascii_digits(text).replace("٬", "").replace(",", "").strip()
    m = re.fullmatch(r"(\d+)\s*" + re.escape(unit), t)
    if not m:
        raise ParseError(f"PaastaCloud plan card: {what} {text!r} isn't a number of {unit}")
    return Decimal(m.group(1))


def _plain(d: Decimal) -> Decimal:
    return d.quantize(Decimal(1)) if d == d.to_integral_value() else d.normalize()


class PaastaAdapter(HttpAdapterMixin):
    provider_id = "paasta"
    source_url = PAGE
    scope = {("paas", "app"), ("storage_component", "app_disk")}
    key_skus = {"PRO", "PROPLUS"}

    def normalize_catalog(self, raw: RawCatalog) -> list[CatalogItem]:
        text = flight_text(raw.content)
        at = text.find('{"plans":[')
        if at < 0:
            raise ParseError("PaastaCloud's pricing page has no calculator data (its layout may have changed)")
        calc = _object_at(text, at)
        plans, clusters, storage = calc.get("plans"), calc.get("clusters"), calc.get("storage")
        if not (isinstance(plans, list) and plans and isinstance(clusters, list) and clusters
                and isinstance(storage, list) and storage):
            raise ParseError("PaastaCloud's calculator data lacks plans, regions or disks")
        widgets = self._widgets(text)
        facts = self._facts(text)
        price_date = raw.fetched_at.date().isoformat()  # read live, so its prices are today's
        items = [self._plan(raw, p, widgets, facts, price_date) for p in plans]
        regions = {}
        for c in clusters:
            if not isinstance(c, dict) or not c.get("id") or not c.get("name") or not c.get("locationName"):
                raise ParseError(f"PaastaCloud region without an id, name or location: {c!r}"[:200])
            regions[c["id"]] = c
        items += [self._disk(raw, s, regions, widgets, price_date) for s in storage]
        skus = [i.sku for i in items]
        if len(set(skus)) != len(skus):
            raise ParseError(f"PaastaCloud's page repeats a plan or disk: {skus}")
        return items

    @staticmethod
    def _widgets(text: str) -> dict[tuple[str, str], dict[str, Any]]:
        """Each card's price widget, by (product, plan id)."""
        out: dict[tuple[str, str], dict[str, Any]] = {}
        for m in re.finditer(r'\{"plan":\{"product":"', text):
            w = _object_at(text, m.start())
            p = w.get("plan") or {}
            out[(str(p.get("product")), str(p.get("plan")))] = w
        return out

    @staticmethod
    def _facts(text: str) -> list[dict[str, str]]:
        """Each plan card's facts, in page order: cpu, memory, network, traffic_alert."""
        cards: list[dict[str, str]] = []
        for m in FACT.finditer(text):
            key = FACT_LABELS[m.group(1)]
            if key == "cpu":
                cards.append({})
            elif not cards:
                raise ParseError(f"PaastaCloud plan card: '{m.group(1)}' before the card's CPU")
            cards[-1][key] = m.group(2)
        return cards

    def _plan(self, raw: RawCatalog, p: Any, widgets: dict, facts: list[dict[str, str]],
              price_date: str) -> CatalogItem:
        if not isinstance(p, dict) or not p.get("id") or not p.get("name"):
            raise ParseError(f"PaastaCloud plan without an id or name: {p!r}"[:200])
        pid, name = str(p["id"]), str(p["name"]).strip()
        milli = _int(p.get("cpuMillicores"), f"{name} CPU")
        mib = _int(p.get("memoryMib"), f"{name} memory")
        monthly = _int(p.get("monthlyPrice"), f"{name} monthly price")
        hourly = _int(p.get("hourlyPrice"), f"{name} hourly price")
        w = widgets.get(("service", pid))
        if w is None:
            raise ParseError(f"PaastaCloud plan {name}: its card's price isn't on the page")
        terms = (w.get("plan") or {}).get("prices") or {}
        if terms.get("1") != monthly or w.get("hourly") != hourly:
            raise ParseError(f"PaastaCloud plan {name}: the card says {terms.get('1')!r} a month and "
                             f"{w.get('hourly')!r} an hour, the calculator {monthly} and {hourly}")
        if not all(isinstance(terms.get(k), int) and terms[k] > 0 for k in TERMS_MONTHS):
            raise ParseError(f"PaastaCloud plan {name}: its 1/3/6/12-month prices are incomplete ({terms!r})")
        card = [f for f in facts if f.get("cpu") and _amount(f["cpu"], "m", "CPU") == milli
                and _amount(f.get("memory", ""), "MiB", "memory") == mib]
        if len(card) != 1:
            raise ParseError(f"PaastaCloud plan {name}: {len(card)} cards with {milli}m and {mib} MiB, not one")
        card_facts = card[0]
        if "network" not in card_facts or "traffic_alert" not in card_facts:
            raise ParseError(f"PaastaCloud plan {name}: its card lacks the network speed or traffic alert")
        network = _amount(card_facts["network"], "Mbps", "network speed")
        alert_text = card_facts["traffic_alert"].strip()
        alert = None if alert_text == "ندارد" else _amount(alert_text, "GiB", "traffic alert")
        cpu = _plain(Decimal(milli) / MILLI)
        ram = _plain(Decimal(mib) / MIB_PER_GIB)
        attrs: dict[str, Any] = {
            "cpu_millicores": milli,
            "memory_mib": mib,
            "network_mbps": int(network),
            "traffic_charged": False,  # "آستانهٔ ترافیک فقط برای هشدار مصرف است و هزینهٔ جداگانه ایجاد نمی‌کند"
            "traffic_alert_gib": None if alert is None else int(alert),
            "term_prices_toman": {k: str(terms[k]) for k in TERMS_MONTHS},
            "billing": "monthly_prepaid_or_hourly_payg",
            "disk_included_gb": 0,  # persistent disk is bought apart, per GiB (the app_disk rows)
            "same_price_every_region": True,
        }
        return base_item(
            self.provider_id, raw, service_type="paas", pricing_model="fixed_sku_hourly_monthly",
            product_family="app", sku=pid.upper(), name=name, cpu_cores=cpu, cpu_unit="vCPU", cpu_shared=None,
            ram_gb=ram, storage_gb=None, billing_period="month", price_toman=Decimal(monthly),
            hourly_price_toman=Decimal(hourly), unit="plan_month", tax_included=None, source_url=PAGE,
            source_price_date=price_date, region_country=None, region="Tehran, Iran, Europe",
            notes=(f"{milli}m CPU, {mib} MiB per app instance; network {int(network)} Mbps; traffic not charged"
                   f"{'' if alert is None else f' (alert at {int(alert)} GiB)'}; disk extra per GiB; "
                   "monthly prepaid or hourly PAYG; VAT not stated."),
            attributes=attrs,
        )

    def _disk(self, raw: RawCatalog, s: Any, regions: dict, widgets: dict, price_date: str) -> CatalogItem:
        if not isinstance(s, dict) or not s.get("id") or not s.get("name"):
            raise ParseError(f"PaastaCloud disk without an id or name: {s!r}"[:200])
        name = str(s["name"]).strip()
        region = regions.get(s.get("clusterId"))
        if region is None:
            raise ParseError(f"PaastaCloud disk {name}: its region {s.get('clusterId')!r} isn't listed on the page")
        monthly = _int(s.get("monthlyPrice"), f"disk {name} monthly price")
        hourly = _int(s.get("hourlyPrice"), f"disk {name} hourly price")
        lo, hi = _int(s.get("minSizeGb"), f"disk {name} minimum"), _int(s.get("maxSizeGb"), f"disk {name} maximum")
        w = widgets.get(("volume", str(s["id"])))
        if w is None or ((w.get("plan") or {}).get("prices") or {}).get("1") != monthly or w.get("hourly") != hourly:
            raise ParseError(f"PaastaCloud disk {name} ({region['name']}): its card's price is missing or disagrees")
        country, region_en = REGION_COUNTRY.get(region["locationName"], (None, region["locationName"]))
        return base_item(
            self.provider_id, raw, service_type="storage_component", pricing_model="component_rate",
            product_family="app_disk", sku=f"DISK-{str(s['id'])[:8]}", name=f"{name} ({region['name']})",
            region_country=country, region=region_en, datacenter=region["name"], billing_period="month",
            price_toman=Decimal(monthly), hourly_price_toman=Decimal(hourly), unit="gb_month", tax_included=None,
            source_url=PAGE, source_price_date=price_date,
            notes=f"persistent disk for one app, per GiB a month, {lo} to {hi} GiB; VAT not stated.",
            attributes={"disk_name_fa": name, "region_fa": region["locationName"], "cluster": region["name"],
                        "min_gib": lo, "max_gib": hi, "access_mode": s.get("accessMode")},
        )
