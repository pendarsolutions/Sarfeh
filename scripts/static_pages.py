"""Plain HTML pages from the public price table, for search engines and for anyone without JavaScript.

    python scripts/static_pages.py --www ~/sarfeh/www

The price page (site/src/Prices.tsx) is a script that reads prices.json in the browser, so a search engine that
doesn't run scripts finds an empty page, and there is no page for a search like "the price of a 2-core cloud server"
or "HostIran's cloud prices". From the same prices.json this writes, under the site's folder:

* prices/<cpu>cpu-<ram>gb/   one page per server size: every provider's price for it, cheapest first;
* prices/<provider>/         one page per provider: its price for each size, and where it stands among the others;
* prices/index.html          the comparison of the page's first size, inside the page's own root element, where the
                             script replaces it as it starts (an older copy there is replaced, not added to);
* sitemap.xml                every page above, plus the site's own.

The pages use the site's stylesheet and frame, and the price page's words (site/src/strings.ts), in Persian. Every
figure is shown as the table states it: nothing here works out a price.

The reader writes them after each refresh (refresh_prices.write_outputs) and deploy.sh after each deploy, which puts
the price page back as it was built. A page left over from a provider or size that is gone is removed. Without a
built price page in the folder (a test, a fresh checkout) nothing is written. Standard library only.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SITE = os.environ.get("SARFEH_SITE_URL", "https://pendarsolutions.ir/sarfeh/")
#: the disk of the sizes that get a page: the price page's own first choice; the other disks are linked from them
DISK = 50
MANIFEST = ".static-pages.json"
SLUG = re.compile(r"^(?:\d+cpu-\d+gb|[a-z][a-z0-9]{1,30})$")
ROOT_DIV = re.compile(r'<div id="root">(?:<!--static-->.*?<!--/static-->)?</div>', re.S)
HEAD_LINK = re.compile(r'<link\b[^>]*\brel="(?:icon|apple-touch-icon|stylesheet)"[^>]*>')

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
MONTHS = ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")

# the price page's words (site/src/strings.ts), in Persian
TRAFFIC = {
    "included_quota": "{n} گیگابایت ترافیک در ماه",
    "fair_use": "ترافیک نامحدود با مصرف منصفانه",
    "unlimited": "ترافیک نامحدود",
    "unlimited_rate_limited": "ترافیک نامحدود با سرعت محدود",
    "metered": "ترافیک جدا حساب می‌شود",
    "metered_download": "ترافیک جدا حساب می‌شود",
}
TRAFFIC_IN = "{n} گیگابایت ترافیک دریافتی در ماه"
TRAFFIC_IN_OUT_FREE = "{n} گیگابایت ترافیک دریافتی در ماه؛ ترافیک ارسالی رایگان"
TRAFFIC_UNKNOWN = "شرایط ترافیک منتشر نشده"
DISK_TYPE = {"ssd": "SSD", "hot_ssd": "SSD", "nvme": "NVMe", "hdd": "HDD", "sas": "SAS",
             "hybrid": "هیبرید (HDD + SSD)"}
MISSING = {
    "starting_price_only": "فقط «شروع قیمت» را منتشر می‌کند، پس قیمت دقیقی برای مقایسه نیست.",
    "nothing_this_size": "پلنی که این اندازه را پوشش دهد ندارد، یا قیمتش دقیق به دست نمی‌آید.",
    "terms_not_stated": "پلن این اندازه را دارد، ولی شرایط ترافیکش اعلام نشده، پس قیمت دقیقش حساب نمی‌شود.",
}
SCOPE = ("این صفحه قیمت و مشخصاتِ اعلام‌شده را مقایسه می‌کند، نه کیفیت شبکه، پشتیبانی یا پایداری را. "
         "مدل و نسل پردازنده را هم بیشتر ارائه‌دهندگان اعلام نمی‌کنند.")


# ---------- words and numbers


def fa(text: Any) -> str:
    return str(text).translate(FA_DIGITS)


def money(digits: str) -> str:
    """A whole number of Toman as the page writes it: ۲۰٬۵۷۴٬۴۳۹."""
    return fa(re.sub(r"\B(?=(\d{3})+(?!\d))", "٬", str(digits)))


def jalali(iso: str) -> str:
    """A Gregorian date (YYYY-MM-DD...) in the Solar Hijri calendar, as the page writes it: ۱۵ آذر ۱۴۰۵."""
    try:
        gy, gm, gd = (int(p) for p in iso[:10].split("-"))
    except ValueError:
        return iso
    days_before = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 + gd + days_before[gm - 1]
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    jm, jd = (1 + days // 31, 1 + days % 31) if days < 186 else (7 + (days - 186) // 30, 1 + (days - 186) % 30)
    return fa(f"{jd} {MONTHS[jm - 1]} {jy}")


def host(url: str) -> str:
    return (urlsplit(url).hostname or url).removeprefix("www.")


def e(text: Any) -> str:
    return html.escape(str(text), quote=True)


def plan_text(o: dict[str, Any]) -> str:
    if o["kind"] == "components":
        return f"قیمت از روی اجزا، کلاس {o.get('plan') or ''}"
    if o["kind"] == "by_size":
        return "قیمت بر اساس اندازه"
    return o.get("plan_name") or o.get("plan") or ""


def plan_cell(o: dict[str, Any]) -> str:
    """The plan's name, and under it the provider's service level, since one name can be sold on several."""
    level = ""
    if o.get("cluster"):
        level = f"سطح سرویس: {o['cluster']}" + (f"، نسل {o['generation']}" if o.get("generation") else "")
    elif o.get("generation"):
        level = f"نسل سخت‌افزار: {o['generation']}"
    note = f'<span class="note"><bdi>{e(level)}</bdi></span>' if level else ""
    return f'<td class="st-wrap"><bdi>{e(plan_text(o))}</bdi>{note}</td>'


def specs_text(o: dict[str, Any]) -> str:
    disk = DISK_TYPE.get(o.get("disk_type") or "", "دیسک")
    return f"{fa(o['cpu'])} هسته، {fa(o['ram_gb'])} گیگ رم، {fa(o['disk_gb'])} گیگ {disk}"


def traffic_text(o: dict[str, Any]) -> str:
    n = money(o.get("included_traffic_gb") or "")
    if o["traffic"] == "included_quota" and o.get("included_traffic_direction") == "upload":
        return (TRAFFIC_IN_OUT_FREE if o.get("outbound_traffic_free") else TRAFFIC_IN).format(n=n)
    return TRAFFIC.get(o["traffic"], TRAFFIC_UNKNOWN).format(n=n)


def cpu_text(o: dict[str, Any]) -> str:
    shared = o.get("cpu_shared")
    return "اعلام نشده" if shared is None else ("اشتراکی" if shared else "اختصاصی")


def condition_text(c: dict[str, Any]) -> str | None:
    """A condition in words (site/src/Prices.tsx: conditionText), or nothing for one these pages don't know."""
    cid = c.get("id")
    if cid == "ipv4_assumed":
        return "یک IPv4 جزو پلن فرض شده؛ ارائه‌دهنده صریح ننوشته"
    if cid == "ipv4_included":
        return "یک IPv4 رایگان همراه پلن"
    if cid == "traffic_not_stated":
        return "بدون ترافیک حساب شده؛ ارائه‌دهنده شرایط ترافیک را منتشر نکرده"
    if cid == "traffic_abuse_rate" and c.get("toman"):
        return f"دانلود و آپلود رایگان؛ فقط در صورت سوءاستفاده، دانلود گیگابایتی {money(c['toman'])} تومان"
    if cid == "terms_by_provider" and c.get("date"):
        return f"شرایط ترافیک، IP و پردازنده را خود ارائه‌دهنده کتبی اعلام کرده ({jalali(c['date'])})"
    if cid == "submitted_by_provider" and c.get("date"):
        return f"قیمت‌ها و شرایط را خود ارائه‌دهنده در صرفه ثبت کرده ({jalali(c['date'])})"
    if cid == "ipv4_priced" and c.get("toman"):
        return f"شامل {money(c['toman'])} تومان برای یک IPv4"
    if cid == "vat_rate_not_stated":
        return "مالیات بر ارزش افزوده به این قیمت اضافه می‌شود؛ نرخش را نگفته است"
    if cid == "vat_on_request" and c.get("percent"):
        return f"مالیات بر ارزش افزوده ({fa(c['percent'])}٪) فعلاً از حساب‌های حقیقی گرفته نمی‌شود، مگر خودتان بخواهید"
    if cid == "extra_disk" and c.get("gb") and c.get("toman") and c.get("plan_disk_gb"):
        return (f"شامل {money(c['toman'])} تومان برای {fa(c['gb'])} گیگ دیسک اضافه؛ خود پلن {fa(c['plan_disk_gb'])} "
                "گیگ دیسک دارد")
    if cid == "thirty_day_plan":
        return "قیمت برای ۳۰ روز است، نه ماه تقویمی"
    if cid == "setup_fee" and c.get("days"):
        return f"فهرست قیمت از هزینه راه‌اندازی معادل {fa(c['days'])} روز می‌گوید؛ در این رقم ماهانه نیست"
    return None


# ---------- the table


class Site:
    def __init__(self, table: dict[str, Any], url: str = SITE) -> None:
        self.table = table
        self.url = url if url.endswith("/") else url + "/"
        self.base = urlsplit(self.url).path or "/"
        self.providers: dict[str, dict[str, Any]] = table["providers"]
        self.date = table.get("catalog_date") or ""
        self.sizes = {(s["cpu"], s["ram_gb"], s["disk_gb"]): s for s in table["sizes"]}
        # the sizes with a page: every vCPU and memory pair the table has at DISK
        self.pairs = sorted((c, r) for c, r, d in self.sizes if d == DISK)
        self.listed = sorted({o["provider_id"] for s in table["sizes"] for o in s["offers"]},
                             key=lambda p: self.providers[p]["name_fa"])

    def name(self, pid: str) -> str:
        return self.providers.get(pid, {}).get("name_fa") or pid

    def first_size(self) -> dict[str, Any]:
        """The size the price page opens on (Prices.tsx: settle): 2 vCPU, the middle memory, DISK."""
        cpus = sorted({c for c, _ in self.pairs})
        cpu = 2 if 2 in cpus else cpus[0]
        rams = sorted({r for c, r in self.pairs if c == cpu})
        return self.sizes[(cpu, rams[len(rams) // 2], DISK)]

    # where the pages are
    def prices(self) -> str:
        return f"{self.base}prices/"

    def size_href(self, cpu: int, ram: int) -> str:
        return f"{self.base}prices/{cpu}cpu-{ram}gb/"

    def provider_href(self, pid: str) -> str:
        return f"{self.base}prices/{pid}/"

    def compare_href(self, cpu: int, ram: int, disk: int) -> str:
        return f"{self.base}prices/?cpu={cpu}&amp;ram={ram}&amp;disk={disk}"

    def absolute(self, path: str) -> str:
        return self.url + path.removeprefix(self.base)

    # pieces
    def offers_table(self, size: dict[str, Any], caption: str) -> str:
        rows = []
        for rank, o in enumerate(size["offers"], 1):
            vat = f'<span class="note">به‌علاوه {money(o["vat_toman"])} مالیات</span>' if o.get("vat_toman") else ""
            standing = "ارزان‌ترین" if rank == 1 else f"{fa(o['times_cheapest'])} برابر ارزان‌ترین".replace(".", "٫")
            source = ""
            if o.get("source_url"):
                read = f'<span class="note">{jalali(o["read_on"])}</span>' if o.get("read_on") else ""
                source = f'<a href="{e(o["source_url"])}" rel="noopener noreferrer" dir="ltr">{e(host(o["source_url"]))}</a>{read}'
            rows.append(
                "<tr>"
                f'<td class="num">{fa(rank)}</td>'
                f'<td><a href="{self.provider_href(o["provider_id"])}">{e(self.name(o["provider_id"]))}</a></td>'
                f'<td class="num"><strong>{money(o["monthly_toman"])}</strong>{vat}<span class="note">{standing}</span></td>'
                + plan_cell(o)
                + f'<td>{e(specs_text(o))}<span class="note">پردازنده {cpu_text(o)}</span></td>'
                f'<td class="st-wrap">{e(traffic_text(o))}</td>'
                f"<td>{source}</td>"
                "</tr>"
            )
        head = "".join(f'<th scope="col">{h}</th>' for h in (
            "#", "ارائه‌دهنده", "قیمت ماهانه (تومان)", "پلن", "مشخصات پلن", "ترافیک", "منبع قیمت"))
        return (f'<div class="sb-table-wrap" tabindex="0" role="region" aria-label="{e(caption)}"><table class="sb-table st-table">'
                f'<caption class="sr-only">{e(caption)}</caption><thead><tr>{head}</tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></div>')

    def missing_list(self, size: dict[str, Any]) -> str:
        if not size["missing"]:
            return ""
        items = "".join(f"<li><strong>{e(self.name(m['provider_id']))}:</strong> {MISSING.get(m['reason'], '')}</li>"
                        for m in size["missing"])
        return f'<section class="st-section"><h2>در این مقایسه نیستند</h2><ul class="st-list">{items}</ul></section>'

    def browse(self, here: str = "") -> str:
        """Links to every size and every provider, so each page leads to the others."""
        def link(href: str, text: str) -> str:
            current = ' aria-current="page"' if href == here else ""
            return f'<li><a href="{href}"{current}>{text}</a></li>'

        sizes = "".join(link(self.size_href(c, r), f"{fa(c)} هسته، {fa(r)} گیگ رم") for c, r in self.pairs)
        providers = "".join(link(self.provider_href(p), e(self.name(p))) for p in self.listed)
        return (f'<section class="st-section"><h2>قیمت سرور ابری بر اساس اندازه</h2><ul class="st-links">{sizes}</ul></section>'
                f'<section class="st-section"><h2>قیمت سرور ابری هر ارائه‌دهنده</h2><ul class="st-links">{providers}</ul></section>')

    def frame(self, main: str) -> str:
        """The price page's header and footer (site/src/Shell.tsx) around a page's content."""
        b = self.base
        return (
            '<div class="lp" id="top"><header class="lp-nav">'
            f'<a href="{b}" class="st-brand"><img src="{b}favicon.svg" alt="" width="32" height="32"><span>صرفه</span></a>'
            '<nav class="lp-links" aria-label="صفحه‌ها">'
            f'<a href="{b}prices/">قیمت‌ها</a><a href="{b}performance/">عملکرد</a><a href="{b}reports/">گزارش‌ها</a>'
            f'<a href="{b}submit/">ثبت قیمت</a>'
            f'<a href="{b}">معرفی ابزار</a><a href="{b}docs/fa/">راهنما</a></nav></header>'
            f'<main class="pr-main">{main}</main>'
            '<footer class="lp-footer"><span>صرفه — شفافیت هزینه زیرساخت در ایران</span>'
            '<a href="https://github.com/pendarsolutions/Sarfeh">GitHub</a>'
            f'<a href="{b}docs/fa/">راهنما</a><span>© ۲۰۲۶</span><p class="powered">قدرت‌گرفته از پندار</p></footer></div>'
        )

    def head(self, title: str, description: str, path: str) -> str:
        return (f"<title>{e(title)} | صرفه</title>"
                f'<meta name="description" content="{e(description)}">'
                f'<link rel="canonical" href="{e(self.absolute(path))}">'
                f'<meta property="og:title" content="{e(title)}">'
                f'<meta property="og:description" content="{e(description)}">'
                f'<meta property="og:type" content="website"><meta property="og:url" content="{e(self.absolute(path))}">')

    def updated(self) -> str:
        return f'<p class="note">به‌روزرسانی: {jalali(self.date)}، روزی دو بار از صفحه رسمی هر ارائه‌دهنده</p>' if self.date else ""

    # pages: (path, title, description, main)
    def size_page(self, cpu: int, ram: int) -> tuple[str, str, str, str]:
        size = self.sizes[(cpu, ram, DISK)]
        n, c, r, d = len(size["offers"]), fa(cpu), fa(ram), fa(DISK)
        path = self.size_href(cpu, ram)
        title = f"قیمت سرور ابری {c} هسته و {r} گیگ رم؛ مقایسه {fa(n)} ارائه‌دهنده ایرانی"
        cheapest = size["offers"][0] if size["offers"] else None
        description = (
            (f"ارزان‌ترین سرور ابری {c} هسته، {r} گیگابایت رم و {d} گیگابایت دیسک: {self.name(cheapest['provider_id'])} "
             f"با {money(cheapest['monthly_toman'])} تومان در ماه. " if cheapest else "")
            + f"قیمت {fa(n)} ارائه‌دهنده ایرانی کنار هم، هر کدام از صفحه رسمی خودش، با منبع و تاریخ.")
        others = []
        for disk in sorted(dd for cc, rr, dd in self.sizes if (cc, rr) == (cpu, ram) and dd != DISK):
            other = self.sizes[(cpu, ram, disk)]
            if other["offers"]:
                o = other["offers"][0]
                others.append(f'<li><a href="{self.compare_href(cpu, ram, disk)}">{fa(disk)} گیگابایت دیسک</a>: '
                              f"ارزان‌ترین {e(self.name(o['provider_id']))} با {money(o['monthly_toman'])} تومان در ماه</li>")
        main = (
            f'<nav class="st-crumbs" aria-label="مسیر"><a href="{self.prices()}">قیمت‌ها</a> › {c} هسته، {r} گیگ رم</nav>'
            f'<div class="pr-head"><h1>قیمت سرور ابری {c} هسته و {r} گیگابایت رم</h1>'
            f"<p>{fa(n)} ارائه‌دهنده ایرانی برای {c} هسته پردازنده، {r} گیگابایت رم و {d} گیگابایت دیسک، از ارزان به گران. "
            "هر قیمت از صفحه رسمی همان ارائه‌دهنده خوانده شده و به منبعش لینک دارد.</p>"
            f"{self.updated()}</div>"
            + self.offers_table(size, f"قیمت سرور ابری {c} هسته، {r} گیگ رم و {d} گیگ دیسک")
            + f'<p class="note">{SCOPE} <a href="{self.compare_href(cpu, ram, DISK)}">مقایسه تعاملی این اندازه</a></p>'
            + self.missing_list(size)
            + (f'<section class="st-section"><h2>همین سرور با دیسک دیگر</h2><ul class="st-list">{"".join(others)}</ul></section>'
               if others else "")
            + self.browse(path)
        )
        return path, title, description, main

    def provider_page(self, pid: str) -> tuple[str, str, str, str]:
        name, en = self.name(pid), self.providers[pid].get("name_en") or pid
        path = self.provider_href(pid)
        rows, offers, cheapest_at = [], [], 0
        for cpu, ram in self.pairs:
            size = self.sizes[(cpu, ram, DISK)]
            at = next((i for i, o in enumerate(size["offers"]) if o["provider_id"] == pid), None)
            label = f'<a href="{self.size_href(cpu, ram)}">{fa(cpu)} هسته، {fa(ram)} گیگ رم</a>'
            if at is None:
                why = next((MISSING.get(m["reason"], "") for m in size["missing"] if m["provider_id"] == pid),
                           MISSING["nothing_this_size"])
                rows.append(f'<tr><td>{label}</td><td class="st-wrap" colspan="4">{why}</td></tr>')
                continue
            o = size["offers"][at]
            offers.append(o)
            cheapest_at += at == 0
            standing = f"{fa(at + 1)} از {fa(len(size['offers']))}" + (" (ارزان‌ترین)" if at == 0 else "")
            rows.append(f'<tr><td>{label}</td><td class="num"><strong>{money(o["monthly_toman"])}</strong></td>'
                        f"<td>{standing}</td>" + plan_cell(o) + f"<td>{e(specs_text(o))}</td></tr>")
        head = "".join(f'<th scope="col">{h}</th>' for h in (
            "اندازه", "قیمت ماهانه (تومان)", "جایگاه بین ارائه‌دهندگان", "پلن", "مشخصات پلن"))
        caption = f"قیمت سرور ابری {name} در هر اندازه"
        table = (f'<div class="sb-table-wrap" tabindex="0" role="region" aria-label="{e(caption)}"><table class="sb-table st-table">'
                 f'<caption class="sr-only">{e(caption)}</caption><thead><tr>{head}</tr></thead>'
                 f'<tbody>{"".join(rows)}</tbody></table></div>')
        # what holds for its plans: each sentence once, in the order first met
        terms: dict[str, None] = {}
        for o in offers:
            terms[f"پردازنده: {cpu_text(o)}"] = None
            terms[traffic_text(o)] = None
            if o.get("datacenter"):
                terms[f"مرکز داده: {o['datacenter']}"] = None
            if o.get("cluster"):
                terms[f"سطح سرویس: {o['cluster']}" + (f"، نسل {o['generation']}" if o.get("generation") else "")] = None
            for c in o.get("conditions") or []:
                if text := condition_text(c):
                    terms[text] = None
        sources: dict[str, str] = {}
        for o in offers:
            if o.get("source_url"):
                sources[o["source_url"]] = max(sources.get(o["source_url"], ""), o.get("read_on") or "")
        source = "".join(
            f'<li><a href="{e(u)}" rel="noopener noreferrer" dir="ltr">{e(host(u))}</a>'
            + (f"، خوانده‌شده در {jalali(read)}" if read else "") + "</li>" for u, read in sources.items())
        title = f"قیمت سرور ابری {name} ({en})، کنار ارائه‌دهندگان دیگر"
        description = (f"قیمت سرور ابری {name} ({en}) در {fa(len(offers))} اندازه، از صفحه رسمی خودش، و جایگاهش بین "
                       f"{fa(len(self.listed))} ارائه‌دهنده ایرانی که صرفه مقایسه می‌کند. هر قیمت با منبع و تاریخ.")
        website = self.providers[pid].get("website")
        main = (
            f'<nav class="st-crumbs" aria-label="مسیر"><a href="{self.prices()}">قیمت‌ها</a> › {e(name)}</nav>'
            f'<div class="pr-head"><h1>قیمت سرور ابری {e(name)}</h1>'
            f"<p>پلن‌های {e(name)} برای هر اندازه‌ای که صرفه مقایسه می‌کند (با {fa(DISK)} گیگابایت دیسک)، و جایگاهش بین "
            "ارائه‌دهندگانی که همان اندازه را دارند. برای هر اندازه، ارزان‌ترین پلنی آمده که آن را پوشش می‌دهد.</p>"
            + (f"<p>در {fa(cheapest_at)} اندازه، ارزان‌ترین ارائه‌دهنده است.</p>" if cheapest_at else "")
            + f"{self.updated()}</div>"
            + table
            + ('<section class="st-section"><h2>شرایط</h2><ul class="st-list">'
               + "".join(f"<li>{e(t)}</li>" for t in terms) + "</ul></section>" if terms else "")
            + (f'<section class="st-section"><h2>منبع قیمت</h2><ul class="st-list">{source}'
               + (f'<li>وب‌سایت: <a href="{e(website)}" rel="noopener noreferrer" dir="ltr">{e(host(website))}</a></li>'
                  if website else "") + "</ul></section>")
            + f'<p class="note">{SCOPE}</p>'
            + self.browse(path)
        )
        return path, title, description, main

    def snapshot(self) -> str:
        """The price page's first comparison, for its root element."""
        size = self.first_size()
        c, r, d = fa(size["cpu"]), fa(size["ram_gb"]), fa(size["disk_gb"])
        return (
            '<div class="pr-head"><h1>قیمت سرور ابری در ایران، کنار هم</h1>'
            "<p>یک اندازه سرور، نزد همه ارائه‌دهندگان. هر قیمت از صفحه رسمی همان ارائه‌دهنده خوانده شده و به منبعش لینک دارد.</p>"
            f"{self.updated()}</div>"
            f'<section class="st-section"><h2>{fa(len(size["offers"]))} ارائه‌دهنده برای {c} هسته پردازنده، {r} گیگابایت رم '
            f"و {d} گیگابایت دیسک</h2>"
            + self.offers_table(size, f"قیمت سرور ابری {c} هسته، {r} گیگ رم و {d} گیگ دیسک")
            + "</section>"
            + self.browse()
        )


# ---------- files


def page(site: Site, links: list[str], title: str, description: str, path: str, main: str) -> str:
    return ('<!doctype html><html lang="fa" dir="rtl"><head><meta charset="UTF-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="color-scheme" content="light dark">'
            + site.head(title, description, path) + "".join(links)
            + f"</head><body>{site.frame(main)}</body></html>\n")


def with_canonical(doc: str, href: str) -> str:
    if 'rel="canonical"' in doc:
        return doc
    return doc.replace("</head>", f'    <link rel="canonical" href="{e(href)}" />\n  </head>', 1)


def put(path: Path, text: str) -> None:
    """Write a file whole or not at all, and only if it changed."""
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def sitemap(site: Site, paths: list[str]) -> str:
    def url(path: str, lastmod: str = "") -> str:
        mod = f"<lastmod>{site.date}</lastmod>" if lastmod else ""
        return f"<url><loc>{e(site.absolute(path))}</loc>{mod}</url>"

    fixed = [url(site.base), url(site.prices(), site.date), url(f"{site.base}performance/"), url(f"{site.base}reports/"),
             url(f"{site.base}submit/"), url(f"{site.base}docs/fa/"), url(f"{site.base}docs/")]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(fixed + [url(p, site.date) for p in paths]) + "\n</urlset>\n")


def write(www: Path, url: str = SITE) -> list[str]:
    """Write every page under www (the site's folder, prices.json in it). Returns the pages' paths, or nothing
    when there is no built price page to take the frame from."""
    shell = www / "prices" / "index.html"
    table_file = www / "prices.json"
    if not shell.exists() or not table_file.exists():
        return []
    template = shell.read_text(encoding="utf-8")
    links = HEAD_LINK.findall(template)
    if not any('rel="stylesheet"' in link for link in links) or not ROOT_DIV.search(template):
        return []
    site = Site(json.loads(table_file.read_text(encoding="utf-8")), url)

    pages = [site.size_page(c, r) for c, r in site.pairs] + [site.provider_page(p) for p in site.listed]
    made = []
    for path, title, description, main in pages:
        put(www / path.removeprefix(site.base) / "index.html", page(site, links, title, description, path, main))
        made.append(path)

    # the price page itself: its first comparison inside the root, which the script replaces as it starts
    snapshot = f'<div id="root"><!--static-->{site.frame(site.snapshot())}<!--/static--></div>'
    put(shell, with_canonical(ROOT_DIV.sub(lambda _: snapshot, template, count=1), site.absolute(site.prices())))
    for other, href in ((www / "index.html", site.url),
                        (www / "performance" / "index.html", site.absolute(f"{site.base}performance/")),
                        (www / "reports" / "index.html", site.absolute(f"{site.base}reports/"))):
        if other.exists():
            put(other, with_canonical(other.read_text(encoding="utf-8"), href))
    put(www / "sitemap.xml", sitemap(site, made))

    # pages from a size or provider no longer in the table
    manifest = www / "prices" / MANIFEST
    names = sorted(p.removeprefix(site.prices()).strip("/") for p in made)
    try:
        before = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        before = []
    for gone in set(before) - set(names):
        if isinstance(gone, str) and SLUG.match(gone) and (www / "prices" / gone).is_dir():
            shutil.rmtree(www / "prices" / gone)
    put(manifest, json.dumps(names) + "\n")
    return made


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--www", type=Path, required=True, help="the site's folder, with prices.json and the built price page")
    parser.add_argument("--site", default=SITE, help=f"the site's address, for links and the sitemap (default {SITE})")
    args = parser.parse_args(argv)
    made = write(args.www, args.site)
    if not made:
        print(f"nothing written: {args.www} has no prices.json or no built price page", file=sys.stderr)
        return 1
    print(f"{len(made)} pages, the price page's snapshot and sitemap.xml written under {args.www}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
