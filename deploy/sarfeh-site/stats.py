#!/usr/bin/env python3
"""Visit counts for pendarsolutions.ir/sarfeh/, read from the web server's own log: the owner's private panel.

sarfeh-stats.timer runs this every ten minutes (see README.md). A run takes the access log away from nginx, adds
what is in it to the counts in state/stats.json, deletes it, and writes the panel's pages into stats/, which nginx
serves at /sarfeh/admin/visits/ beside the price submissions page (/sarfeh/admin/). Nothing runs in a visitor's
browser and no cookie is set.

Who is on the site right now: sarfeh-stats-live.service runs this with --live, which every 20 seconds reads the log
not yet counted (without taking it) on top of the last 30 minutes kept in the state, and writes stats/live.json for
the panel's "Right now" page. With no script on the pages, "on the site" means "opened a page in the last minutes".

What is kept is counts per day. To count a person once a day, a visitor is the pair (address without its last part,
browser), hashed with a random key that is thrown away when the day ends: the counts can't be traced back to anyone,
or joined from one day to the next. Automated requests are counted apart. So are the owner's own visits: whoever
opens an admin page (behind the password) is left out of that day's counts.

Standard library only, so it runs with the server's own python3.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import secrets
import subprocess
import time
import urllib.error
import urllib.request
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import parse_qs, urlsplit

TEHRAN = timezone(timedelta(hours=3, minutes=30))  # days are counted as visitors live them
SITE_HOST = "pendarsolutions.ir"
BASE = "/sarfeh/"
REPO = "pendarsolutions/Sarfeh"
CONTAINER = "sarfeh-site"
PAGES = {BASE: "home", BASE + "prices/": "prices", BASE + "performance/": "performance", BASE + "submit/": "submit"}
PAGE_NAMES = {"prices": "Price comparison", "home": "Home page", "performance": "Performance",
              "submit": "Price submission form", "docs": "Documentation"}
#: how long the live view looks back, and what counts as on the site now
LIVE_WINDOW = timedelta(minutes=30)
NOW_WINDOW = timedelta(minutes=5)
#: the owner's pages, behind the password: opening one marks that visitor as the owner for the day (stats/ is where
#: the panel was until 2026-11-29; it now redirects)
OWNER_PATHS = (BASE + "admin/", BASE + "api/admin/", BASE + "stats/")

#: apps that fetch a page once to draw a link preview, when someone pastes the link. Checked in this order.
PREVIEWS = (("linkedinbot", "LinkedIn"), ("telegrambot", "Telegram"), ("whatsapp", "WhatsApp"), ("slackbot", "Slack"),
            ("discordbot", "Discord"), ("skypeuripreview", "Skype"), ("twitterbot", "X"),
            ("facebookexternalhit", "Facebook"))
APPLE = "Apple apps"
CRAWLER = re.compile(r"bot\b|bot/|crawl|spider|slurp|archiver|bingpreview", re.I)
#: crawlers, and programs that aren't a person looking at the page
AUTOMATED = re.compile(CRAWLER.pattern + r"|curl|wget|python|httpx|go-http|java/|okhttp|headless|lighthouse|pingdom"
                       r"|uptime|monitor|scan|axios|node-fetch|libwww|scrapy|http-?client|feed|postman|insomnia", re.I)
SOURCES = {"lnkd.in": "linkedin.com", "com.linkedin.android": "linkedin.com", "t.co": "x.com",
           "twitter.com": "x.com", "org.telegram.messenger": "telegram.org", "t.me": "telegram.org",
           "web.telegram.org": "telegram.org", "com.google.android.gm": "mail.google.com"}
SOURCE_NAMES = {"": "Direct, or not told", "linkedin.com": "LinkedIn", "github.com": "GitHub", "x.com": "X",
                "telegram.org": "Telegram", "google.com": "Google", "mail.google.com": "Gmail",
                SITE_HOST: "pendarsolutions.ir (other pages)"}
COUNTRIES = {"IR": "Iran", "DE": "Germany", "US": "United States", "NL": "Netherlands", "GB": "United Kingdom",
             "FR": "France", "TR": "Turkey", "AE": "United Arab Emirates", "CA": "Canada", "FI": "Finland",
             "AT": "Austria", "SE": "Sweden", "T1": "Tor", "": "Not recorded"}
DEVICES = {"phone": "Phone", "desktop": "Computer", "tablet": "Tablet"}

# nginx's stock "main" line (what the container wrote before this log existed), and the JSON line site.conf writes now
MAIN_LINE = re.compile(r'^(\S+) - \S+ \[([^\]]+)\] "(\S+) (\S+) [^"]*" (\d{3}) \d+ "([^"]*)" "([^"]*)" "([^"]*)"$')


# --------------------------------------------------------------------------- reading the log


def parse(line: str) -> dict[str, Any] | None:
    """One request, or None for anything else in the log (nginx's own notices, garbage sent by scanners)."""
    line = line.strip()
    try:
        if line.startswith("{"):
            j = json.loads(line)
            return {"time": datetime.fromisoformat(j["t"]), "ip": j["ip"], "cc": j.get("cc", ""), "method": j["m"],
                    "uri": j["u"], "status": int(j["s"]), "referer": j.get("r", ""), "ua": j.get("a", "")}
        m = MAIN_LINE.match(line)
        if m is None:
            return None
        _, when, method, uri, status, referer, ua, forwarded = m.groups()
        return {"time": datetime.strptime(when, "%d/%b/%Y:%H:%M:%S %z"), "ip": "" if forwarded == "-" else forwarded,
                "cc": "", "method": method, "uri": uri, "status": int(status),
                "referer": "" if referer == "-" else referer, "ua": "" if ua == "-" else ua}
    except (ValueError, KeyError, TypeError):
        return None


def short_address(ip: str) -> str:
    """An address without its last part (a /24, or a /48 for IPv6), as site.conf already writes it."""
    ip = ip.split(",")[0].strip()
    if ":" in ip:
        return ":".join(ip.split(":")[:3]) + "::"
    parts = ip.split(".")
    return ".".join(parts[:3]) + ".0" if len(parts) == 4 else ip


def preview_app(ua: str) -> str | None:
    low = ua.lower()
    if "facebookexternalhit" in low and "twitterbot" in low:
        return APPLE  # Apple's link previews name both: Messages, and other apps on an iPhone or a Mac
    return next((name for needle, name in PREVIEWS if needle in low), None)


def device(ua: str) -> str:
    if re.search(r"ipad|tablet", ua, re.I):
        return "tablet"
    return "phone" if re.search(r"mobile|iphone|android", ua, re.I) else "desktop"


def source(referer: str) -> str | None:
    """Where a visit came from: a site's name, "" when the browser didn't say, None for a move within the site."""
    if not referer:
        return ""
    parts = urlsplit(referer)
    host = (parts.hostname or "").lower().removeprefix("www.")
    if host == SITE_HOST:
        return None if parts.path.startswith(BASE) else SITE_HOST
    host = SOURCES.get(host, host)
    if host.endswith(".linkedin.com"):
        host = "linkedin.com"
    if re.fullmatch(r"(www\.)?google\.[a-z.]{2,6}", host):
        host = "google.com"
    return host[:60] if re.fullmatch(r"[a-z0-9.-]+", host) else ""


def page_of(path: str) -> str | None:
    """Which of the site's pages a path is: a page someone reads, never a file one loads (a script, an image, data)."""
    if path in PAGES:
        return PAGES[path]
    last = path.rsplit("/", 1)[-1]
    is_page = "." not in last or last.endswith(".html")
    if path.startswith(BASE + "docs/") and not path.startswith(BASE + "docs/assets/") and is_page:
        return "docs"
    # the plain page of one size or one provider (scripts/static_pages.py), where a search engine sends people
    if path.startswith(BASE + "prices/") and path.endswith("/"):
        return "prices"
    return None


def size_asked(query: str) -> str | None:
    """The server size named in a link to the price page, such as "4-8-100", when someone opened a shared one."""
    q = parse_qs(query)
    try:
        cpu, ram, disk = (int(q[k][0]) for k in ("cpu", "ram", "disk"))
    except (KeyError, ValueError):
        return None
    return f"{cpu}-{ram}-{disk}" if 0 < cpu <= 512 and 0 < ram <= 4096 and 0 < disk <= 100_000 else None


# --------------------------------------------------------------------------- counting


def new_state() -> dict[str, Any]:
    return {"version": 1, "days": {}, "open": {}, "github": {}, "recent": []}


def _recent(state: dict[str, Any], hit: dict[str, Any], **what: Any) -> None:
    """A line for the live view: when, and what, with the visitor only as the day's hash. Kept for LIVE_WINDOW."""
    state.setdefault("recent", []).append({"t": hit["time"].astimezone(UTC).isoformat(timespec="seconds"), **what})


def prune_recent(state: dict[str, Any], now: datetime) -> None:
    since = now - LIVE_WINDOW
    state["recent"] = [r for r in state.get("recent", []) if datetime.fromisoformat(r["t"]) >= since]


def record(state: dict[str, Any], hit: dict[str, Any]) -> None:
    """Add one request to its day. Days still open keep a line per visitor, so the same person is counted once."""
    if not hit["ip"] or hit["method"] != "GET" or hit["status"] not in (200, 304):
        return  # the health check never comes through the edge; a refused sign-in to the panel is a 401
    parts = urlsplit(hit["uri"])
    path, ua = parts.path, hit["ua"]
    day = state["open"].setdefault(hit["time"].astimezone(TEHRAN).date().isoformat(),
                                   {"key": secrets.token_hex(16), "visitors": {}, "previews": {}, "data": 0,
                                    "automated": 0})
    who = hashlib.sha256(f"{day['key']}|{short_address(hit['ip'])}|{ua}".encode()).hexdigest()[:16]

    if path.startswith(OWNER_PATHS):
        day["visitors"].setdefault(who, {})["owner"] = True
        # nor are they on the live view: what they opened earlier in its window goes too
        state["recent"] = [r for r in state.get("recent", []) if r.get("who") != who]
        return
    if path == BASE + "prices.json":
        # the price page fetches it too, and names itself as the referrer; anything else read the open data directly
        if source(hit["referer"]) is not None and not CRAWLER.search(ua):
            day["data"] += 1
        return
    page = page_of(path)
    if page is None:
        return
    app = preview_app(ua)
    if app:
        day["previews"][app] = day["previews"].get(app, 0) + 1
        _recent(state, hit, preview=app, page=page)
        return
    if not ua or AUTOMATED.search(ua):
        day["automated"] += 1
        return
    v = day["visitors"].setdefault(who, {})
    arriving = not v.get("views")  # their first page of the day
    v.setdefault("views", {})
    v["views"][page] = v["views"].get(page, 0) + 1
    src = source(hit["referer"])
    if src is not None and not v.get("src"):
        v["src"] = src  # the first place they came from that day; "" until a referrer names one
    v.setdefault("cc", hit["cc"].upper() if re.fullmatch(r"[A-Za-z0-9]{2}", hit["cc"]) else "")
    v.setdefault("dev", device(ua))
    # The price page writes the size on screen into its address, so a reload names a size too. Only a visit that
    # starts on one came by a link to that comparison (or by coming back to it).
    asked = size_asked(parts.query) if page == "prices" and arriving else None
    if asked:
        v["sizes"] = [asked]
    if not v.get("owner"):
        _recent(state, hit, who=who, page=page, src=src, cc=v["cc"], dev=v["dev"], **({"size": asked} if asked else {}))


def _count(into: dict[str, int], key: str, n: int = 1) -> None:
    into[key] = into.get(key, 0) + n


def summary(day: dict[str, Any]) -> dict[str, Any]:
    """A day's counts, with nothing in them about any one visitor."""
    out: dict[str, Any] = {"visitors": 0, "views": {}, "sources": {}, "countries": {}, "devices": {}, "sizes": {},
                           "shared": 0, "previews": dict(day["previews"]), "data": day["data"],
                           "automated": day["automated"], "own": 0}
    for v in day["visitors"].values():
        if v.get("owner"):
            out["own"] += sum(v.get("views", {}).values())
            continue
        if not v.get("views"):
            continue
        out["visitors"] += 1
        for page, n in v["views"].items():
            _count(out["views"], page, n)
        _count(out["sources"], v.get("src") or "")
        _count(out["countries"], v.get("cc", ""))
        _count(out["devices"], v.get("dev", "desktop"))
        for size in v.get("sizes", []):
            _count(out["sizes"], size)
        out["shared"] += 1 if v.get("sizes") else 0
    return out


def _nothing() -> dict[str, Any]:
    """The counts of a day nobody came."""
    return summary({"visitors": {}, "previews": {}, "data": 0, "automated": 0})


def _merge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    for k, v in b.items():
        if isinstance(v, dict):
            for kk, n in v.items():
                _count(a.setdefault(k, {}), kk, n)
        else:
            a[k] = a.get(k, 0) + v
    return a


def close_days(state: dict[str, Any], today: date) -> None:
    """Days that are over keep their counts only: the per-visitor lines and the day's key are dropped."""
    for iso in sorted(state["open"]):
        if date.fromisoformat(iso) < today:
            done = summary(state["open"].pop(iso))
            state["days"][iso] = _merge(state["days"][iso], done) if iso in state["days"] else done


def ingest(state: dict[str, Any], lines: Iterable[str]) -> int:
    requests = 0
    for line in lines:
        hit = parse(line)
        if hit is not None:
            record(state, hit)
            requests += 1
    return requests


def days_between(state: dict[str, Any], first: date, last: date) -> list[tuple[date, dict[str, Any]]]:
    """Every day from first to last with its counts (zeros for a day nobody came), open days included."""
    out = []
    for i in range((last - first).days + 1):
        d = first + timedelta(days=i)
        iso = d.isoformat()
        counts = _merge(_nothing(), state["days"].get(iso, {}))
        if iso in state["open"]:
            _merge(counts, summary(state["open"][iso]))
        out.append((d, counts))
    return out


# --------------------------------------------------------------------------- right now


def _named(counts: dict[str, int], names: dict[str, str]) -> list[list[Any]]:
    return [[names.get(k, k) or names.get("", "?"), v] for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def _trail(pages: list[str]) -> list[str]:
    """The pages a visitor opened, in order, a page opened again straight after itself shown once with a count."""
    out: list[list[Any]] = []
    for page in pages:
        if out and out[-1][0] == page:
            out[-1][1] += 1
        else:
            out.append([page, 1])
    return [PAGE_NAMES.get(p, p) + (f" ×{k}" if k > 1 else "") for p, k in out]


def live(state: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Who opened a page in the last LIVE_WINDOW, for the panel's "Right now": each visitor only as a row, never with
    anything that could tell who they are (not even the day's hash)."""
    since, here_since = now - LIVE_WINDOW, now - NOW_WINDOW
    seen: set[tuple[Any, ...]] = set()
    rows: list[tuple[datetime, dict[str, Any]]] = []
    for r in state.get("recent", []):
        t = datetime.fromisoformat(r["t"])
        key = (r["t"], r.get("who"), r.get("page"), r.get("preview"))
        # a line can be read twice while the ten-minute run hands the log over; a time ahead of ours is no visit
        if since <= t <= now + timedelta(minutes=1) and key not in seen:
            seen.add(key)
            rows.append((t, r))
    rows.sort(key=lambda tr: tr[0])
    people: dict[str, dict[str, Any]] = {}
    previews = []
    for t, r in rows:
        if "preview" in r:
            previews.append({"t": r["t"], "app": r["preview"], "page": PAGE_NAMES.get(r.get("page", ""), "")})
            continue
        p = people.setdefault(r["who"], {"first": t, "last": t, "times": [], "pages": [], "src": None,
                                         "cc": r.get("cc", ""), "dev": r.get("dev", "desktop"), "size": None})
        p["last"] = t
        p["times"].append(t)
        p["pages"].append(r["page"])
        if p["src"] is None and r.get("src") is not None:
            p["src"] = r["src"]
        p["size"] = r.get("size") or p["size"]
    for who, p in people.items():
        if p["src"] is None:  # their first page today was before the window: where they came from is in the day's line
            day = state["open"].get(p["first"].astimezone(TEHRAN).date().isoformat(), {})
            p["src"] = day.get("visitors", {}).get(who, {}).get("src", "")
    here = [p for p in people.values() if p["last"] >= here_since]
    span = int(LIVE_WINDOW / timedelta(minutes=1))
    minutes = [sum(1 for p in people.values()
                   if any(now - timedelta(minutes=span - i) <= t < now - timedelta(minutes=span - i - 1) for t in p["times"]))
               for i in range(span)]  # oldest first; the last is the minute just gone
    reading: dict[str, int] = {}
    pages: dict[str, int] = {}
    sources: dict[str, int] = {}
    countries: dict[str, int] = {}
    devices: dict[str, int] = {}
    for p in here:
        _count(reading, p["pages"][-1])
    for p in people.values():
        for page in set(p["pages"]):
            _count(pages, page)
        _count(sources, p["src"] or "")
        _count(countries, p["cc"])
        _count(devices, p["dev"])
    order = sorted(people.values(), key=lambda p: p["last"], reverse=True)
    return {
        "at": now.isoformat(timespec="seconds"),
        "window_minutes": span,
        "here_minutes": int(NOW_WINDOW / timedelta(minutes=1)),
        "here": len(here),
        "visitors": len(people),
        "views": sum(len(p["pages"]) for p in people.values()),
        "minutes": minutes,
        "reading": _named(reading, PAGE_NAMES),
        "pages": _named(pages, PAGE_NAMES),
        "sources": _named(sources, SOURCE_NAMES),
        "countries": _named(countries, COUNTRIES),
        "devices": _named(devices, DEVICES),
        "people": [{"last": p["last"].isoformat(timespec="seconds"), "here": p["last"] >= here_since,
                    "pages": _trail(p["pages"]), "src": SOURCE_NAMES.get(p["src"] or "", p["src"]),
                    "country": COUNTRIES.get(p["cc"], p["cc"]), "device": DEVICES.get(p["dev"], p["dev"]),
                    "size": "{} vCPU, {} GB memory, {} GB disk".format(*p["size"].split("-")) if p["size"] else None}
                   for p in order[:60]],
        "previews": previews[::-1][:20],
    }


def write_live(base: Path, now: datetime) -> dict[str, Any]:
    """stats/live.json: the state's last minutes, and whatever nginx has logged since the last count. The log is only
    read, never taken, and nothing read here is saved: the ten-minute run counts it."""
    state_file = base / "state" / "stats.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else new_state()
    logs = base / "logs"
    for f in (logs / "access.log.1", logs / "access.log"):  # the one a count is reading, if one is, then nginx's
        try:
            with f.open(encoding="utf-8", errors="replace") as fh:
                ingest(state, fh)
        except FileNotFoundError:
            pass
    out = live(state, now)
    (base / "stats").mkdir(parents=True, exist_ok=True)
    _write(base / "stats" / "live.json", json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    return out


# --------------------------------------------------------------------------- GitHub


def _github(path: str, token: str | None) -> Any:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "sarfeh-stats"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(f"https://api.github.com{path}", headers=headers),
                                timeout=20) as r:
        return json.load(r)


def read_github(state: dict[str, Any], now: datetime, token: str | None = None, fetch=_github) -> None:
    """Stars, forks, and how often each release's installer was downloaded; at most once an hour. With a token that
    may read the repository's traffic, also who looked at the repository (GitHub keeps only two weeks of that)."""
    gh = state.setdefault("github", {})
    last = gh.get("read_at")
    if last and now - datetime.fromisoformat(last) < timedelta(minutes=55):
        return
    try:
        repo = fetch(f"/repos/{REPO}", token)
        releases = fetch(f"/repos/{REPO}/releases?per_page=30", token)
        rows = []
        for r in releases:
            assets = {a["name"]: a["download_count"] for a in r.get("assets", [])}
            rows.append({"tag": r["tag_name"], "installer": assets.get("install.sh", 0),
                         "bundle": sum(n for name, n in assets.items() if name.endswith(".tar.gz"))})
        today = {"stars": repo["stargazers_count"], "forks": repo["forks_count"], "issues": repo["open_issues_count"],
                 "installer": sum(r["installer"] for r in rows), "bundle": sum(r["bundle"] for r in rows)}
        gh.update(now=today, releases=rows, read_at=now.isoformat(), error=None)
        gh.setdefault("by_day", {})[now.astimezone(TEHRAN).date().isoformat()] = today
        if token:
            for kind in ("views", "clones"):
                for row in fetch(f"/repos/{REPO}/traffic/{kind}", token).get(kind, []):
                    gh.setdefault("traffic", {}).setdefault(row["timestamp"][:10], {}).update(
                        {kind: row["count"], f"{kind}_unique": row["uniques"]})
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError, TypeError) as exc:
        gh["error"] = f"{type(exc).__name__}: {exc}"[:200]


# --------------------------------------------------------------------------- the panel

RANGES = (("week.html", "Last 7 days", 7), ("index.html", "Last 30 days", 30), ("all.html", "All time", None))

# The look of the admin page beside these (site/src/Admin.tsx, styled in site/src/site.css): its nav bar, chips, cards
# and tables, light and dark by the system's setting. These pages are written outside the site's build, so the few
# values they use are copied here as literals from Pendar's tokens (apps/web/src/pendar/tokens.css) and the --series-*
# chart colours in site.css; when one changes there, change it here. The tokens, light / dark:
#   page surface-page, neutral-950 in dark      raised surface-raised       sunken surface-sunken
#   ink ink-default                             ink2 ink-muted              grid line-default
#   axis line-control                           action action-default       on-action ink-on-action
#   series --series-1, brick-600 / brick-400    series-hover brick-700 / brick-300
#   focus focus                                 tip, tip-ink surface-inverse, ink-inverse
#   good success-text                           dot success-line            warn warning-text
#   bar surface-plaster                         logo logo-brick             hover ink-action
#   link ink-link, and accent-strong on hover   badge success-surface
# Type is type-body-default, -body-small, -label, -caption, -heading-large and -small, and -display; corners are
# radius-card (4px) and radius-control (2px). deploy.sh puts the font file beside the pages.
STYLE = """
@font-face { font-family:"Estedad"; src:url("Estedad-wght.woff2") format("woff2"); font-weight:100 900;
  font-display:swap; }
:root { color-scheme: light dark; --page:#ffffff; --raised:#ffffff; --sunken:#f7f7f5; --ink:#2b1d17; --ink2:#5d473c;
  --grid:#d9cfc1; --axis:#8c7a6d; --action:#a5472a; --on-action:#ffffff; --series:#a5472a; --series-hover:#86371f;
  --focus:#15847a; --tip:#2b1d17; --tip-ink:#f7f7f5; --good:#1c662e; --dot:#287f3d; --warn:#814e00;
  --bar:#eceae4; --logo:#a5472a; --hover:#a5472a; --link:#066960; --badge:#e9fdeb; }
@media (prefers-color-scheme: dark) { :root { --page:#2b1d17; --raised:#392720; --sunken:#1d1512; --ink:#eceae4;
  --ink2:#c1b4a6; --grid:#4a332a; --series:#d18c76; --series-hover:#e6ae9d; --focus:#3fb7aa; --tip:#eceae4;
  --tip-ink:#2b1d17; --good:#a0cca5; --dot:#7bb282; --warn:#e0bb95; --bar:#392720; --logo:#eceae4; --hover:#e6ae9d;
  --link:#81cfc5; --badge:#073c16; } }
* { box-sizing: border-box; }
html { -webkit-text-size-adjust:100%; scrollbar-color:var(--axis) var(--sunken); }
body { margin:0; background:var(--page); color:var(--ink); font:16px/1.8 "Estedad","Tahoma","Arial",sans-serif; }
main { max-width:960px; margin:0 auto; padding:40px 24px 64px; display:flex; flex-direction:column; gap:24px; }
main > * { min-width:0; }
h1 { font-size:36px; font-weight:800; line-height:1.3; margin:0; }
h2 { font-size:20px; font-weight:700; line-height:1.5; margin:0 0 16px; }
p { margin:0; }
:focus-visible { outline:2px solid var(--focus); outline-offset:2px; }
.site-bar { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:16px; padding:12px 24px;
  background:var(--bar); }
.lockup { display:inline-flex; align-items:center; gap:9px; padding:8px; color:var(--logo); text-decoration:none;
  font-size:19.2px; font-weight:800; line-height:1; white-space:nowrap; }
.wordmark { flex:none; min-width:0; width:auto; height:60px; fill:currentColor; }
.lockup-rule { width:1.2px; height:24px; background:currentColor; opacity:.35; }
.site-links { display:flex; flex-wrap:wrap; gap:20px; }
.site-links a { padding:4px 0; color:var(--ink); text-decoration:none; }
.site-links a:hover { color:var(--hover); box-shadow:inset 0 -1px; }
.site-repo { display:inline-flex; align-items:center; min-height:44px; padding:0 13px; border-radius:2px; color:var(--ink);
  font-weight:700; line-height:1.5; text-decoration:none; }
.site-repo:hover { background:var(--sunken); }
/* the room of the language button these pages don't have, so the links stand where the site's do */
@media (min-width:961px) { .site-repo { margin-left:46px; } }
.site-foot { display:flex; flex-wrap:wrap; justify-content:center; align-items:center; gap:8px 20px; padding:24px;
  color:var(--ink2); font-size:14px; line-height:1.75; }
.site-foot a { color:var(--link); text-underline-offset:4px; }
.site-foot p { margin:0 0 8px; font-size:13px; line-height:1.6; }
.top { display:flex; flex-wrap:wrap; gap:8px 24px; align-items:baseline; justify-content:space-between; }
.muted { color:var(--ink2); font-size:13px; line-height:1.6; }
.admin-nav { display:flex; gap:8px; border-bottom:1px solid var(--grid); }
.admin-nav a { display:inline-flex; align-items:center; gap:8px; padding:12px 16px; margin-bottom:-1px;
  border-bottom:2px solid transparent; text-decoration:none; color:var(--ink2); font-size:14px; font-weight:500;
  line-height:1.5; }
.admin-nav a:hover { color:var(--ink); }
.admin-nav a[aria-current] { color:var(--ink); border-bottom-color:var(--action); }
.badge { border-radius:2px; padding:0 8px; background:var(--bar); color:var(--ink); white-space:nowrap; }
.badge.some { background:var(--badge); color:var(--good); }
.ranges { display:flex; flex-wrap:wrap; gap:8px; }
.ranges a { display:inline-flex; align-items:center; min-height:44px; padding:0 12px; border:1px solid var(--axis);
  border-radius:2px; text-decoration:none; color:var(--ink); font-weight:700; line-height:1.5; }
.ranges a:hover { background:var(--sunken); }
.ranges a[aria-current] { background:var(--action); border-color:var(--action); color:var(--on-action); }
.card { min-width:0; background:var(--raised); border:1px solid var(--grid); border-radius:4px; padding:20px; }
.grid { display:grid; gap:16px; grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr)); }
.lead { display:grid; gap:16px; grid-template-columns:minmax(220px,1fr) 2fr; }
.hero b { display:block; font-size:46px; line-height:1.25; font-weight:900; }
.tiles { display:grid; gap:16px; grid-template-columns:repeat(3,minmax(0,1fr)); }
.tile { padding:16px; }
.tile b { display:block; font-size:28px; font-weight:800; line-height:1.35; }
.tile span, .hero span { display:block; color:var(--ink2); font-size:13px; line-height:1.6; }
.scroll { overflow-x:auto; } svg { display:block; min-width:640px; width:100%; height:auto; }
svg text { fill:var(--ink2); font-size:12px; }
svg text.value { fill:var(--ink); font-weight:700; }
.bar { fill:var(--series); } .col:hover .bar, .col:focus-within .bar { fill:var(--series-hover); }
.hit { fill:transparent; outline:none; } .hit:focus-visible { stroke:var(--focus); stroke-width:2; }
.rank { list-style:none; margin:0; padding:0; display:grid; gap:8px; font-size:14px; line-height:1.75; }
.rank li { display:grid; grid-template-columns:minmax(0,11em) 1fr; gap:12px; align-items:center; }
.rank .name { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.rank .track { display:flex; align-items:center; gap:8px; min-width:0; }
.rank .fill { height:12px; min-width:2px; background:var(--series); border-radius:0 2px 2px 0; }
.rank .val { font-weight:700; }
.scroll:has(> table) { border:1px solid var(--grid); border-radius:2px; }
table { border-collapse:collapse; width:100%; font-size:14px; line-height:1.75; }
th, td { text-align:right; padding:8px 12px; border-bottom:1px solid var(--grid); white-space:nowrap; }
th:first-child, td:first-child { text-align:left; white-space:normal; }
th { color:var(--ink2); background:var(--sunken); font-weight:500; line-height:1.5; }
tbody tr:last-child td { border-bottom:0; }
details { margin-top:16px; } details[open] summary { margin-bottom:12px; }
details td:first-child { white-space:nowrap; } details th { white-space:normal; vertical-align:bottom; }
summary { cursor:pointer; color:var(--ink2); font-size:14px; font-weight:500; line-height:1.5; }
.notes { margin:0; padding-left:20px; } .notes li { margin:4px 0; color:var(--ink2); font-size:13px; line-height:1.6; }
#tip { position:fixed; z-index:9; pointer-events:none; background:var(--tip); color:var(--tip-ink); padding:8px 12px;
  border-radius:2px; font-size:13px; line-height:1.6; box-shadow:0 1px 3px #2b1d171f,0 8px 24px #2b1d172e; }
#tip b { display:block; font-size:16px; }
@media (max-width:960px) { .site-links { display:none; } }
@media (max-width:600px) { .site-bar { padding:12px 16px; } .site-repo { display:none; } }
@media (max-width:720px) { main { padding:32px 16px 48px; } .lead { grid-template-columns:1fr; } .card { padding:16px; }
  .tiles { grid-template-columns:repeat(2,minmax(0,1fr)); } }
"""

# The bar and the footer of the site's other pages (Shell.tsx), in English and without the language button. On a narrow
# screen the site hides the links, then GitHub, and so do these. The mark is wordmarkEn in apps/web/src/pendar/logo.ts.
WORDMARK = ("M250 20H260V30H270V40H260V70H250ZM80 20V30H60V20ZM150 30H160V60H150ZM160 70V60H180V30H160V20H180V0H1"
            "90V70ZM30 20V30H10V60H30V70H10V90H0V20ZM230 30H240V70H210V60H230V50H210V40H230ZM230 30H200V20H230ZM6"
            "0 60H50V30H60V40H80V30H90V50H60ZM60 60H90V70H60ZM130 30H110V70H100V20H130ZM130 30H140V70H130ZM270 30"
            "V20H290V30ZM40 60H30V30H40ZM210 60H200V50H210Z")
HEADER = f"""<header class="site-bar">
<a class="lockup" href="{BASE}" aria-label="Sarfeh"><svg class="wordmark" viewBox="0 0 290 90" aria-hidden="true"><path d="{WORDMARK}"/></svg>
<span class="lockup-rule"></span><span>Sarfeh</span></a>
<nav class="site-links" aria-label="Pages"><a href="{BASE}prices/">Prices</a><a href="{BASE}performance/">Performance</a>
<a href="{BASE}submit/">Submit prices</a><a href="{BASE}">The tool</a><a href="{BASE}docs/">Docs</a></nav>
<a class="site-repo" href="https://github.com/{REPO}">GitHub</a>
</header>"""
FOOTER = f"""<footer class="site-foot"><span>Sarfeh — infrastructure cost transparency for Iran</span>
<a href="https://github.com/{REPO}">GitHub</a><a href="{BASE}docs/">Docs</a>
<a href="https://github.com/{REPO}/blob/main/LICENSE">Apache 2.0 license</a><span>© 2026</span><p>Powered by Pendar</p></footer>"""
CURRENT = ' aria-current="page"'


def admin_nav(current: str) -> str:
    """The admin pages' tabs. The badge says how many are on the site now; it stays hidden until a script knows."""
    tabs = (("../", "Price submissions", ""), ("./", "Visits", ""),
            ("live.html", "Right now", '<span class="badge" id="now" hidden></span>'))
    return '<nav class="admin-nav" aria-label="Admin">' + "".join(
        f'<a href="{href}"{CURRENT if name == current else ""}>{name}{badge}</a>' for href, name, badge in tabs) + "</nav>"


# The hover layer: the same figures are in the table under each chart, so this only saves a click.
SCRIPT = """
(function () {
  var tip = document.createElement("div");
  tip.id = "tip"; tip.hidden = true; document.body.appendChild(tip);
  function show(el, x, y) {
    var parts = el.getAttribute("data-tip").split("|");
    tip.textContent = "";
    parts.forEach(function (text, i) {
      var line = document.createElement(i === 1 ? "b" : "div");
      line.textContent = text; tip.appendChild(line);
    });
    tip.hidden = false;
    var w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.max(8, Math.min(x - w / 2, window.innerWidth - w - 8)) + "px";
    tip.style.top = (y - h - 12 < 8 ? y + 16 : y - h - 12) + "px";
  }
  function hide() { tip.hidden = true; }
  document.querySelectorAll("[data-tip]").forEach(function (el) {
    el.addEventListener("pointermove", function (e) { show(el, e.clientX, e.clientY); });
    el.addEventListener("pointerleave", hide);
    el.addEventListener("focus", function () { var r = el.getBoundingClientRect(); show(el, r.left + r.width / 2, r.top + 24); });
    el.addEventListener("blur", hide);
  });
  // on a narrow screen the chart scrolls sideways: start at its newest day
  document.querySelectorAll(".scroll").forEach(function (el) {
    if (el.querySelector("svg")) el.scrollLeft = el.scrollWidth;
  });
  // how many are on the site now, beside its tab, as on the admin page; nothing when that can't be read
  function badge(here) {
    var b = document.getElementById("now");
    b.hidden = typeof here !== "number";
    if (b.hidden) return;
    b.textContent = here.toLocaleString("en-US");
    b.title = b.textContent + " in the last 5 minutes";
    b.className = here > 0 ? "badge some" : "badge";
  }
  function count() {
    if (document.hidden) return;
    fetch("live.json", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (d) { badge(d.here); })
      .catch(function () { badge(null); });
  }
  count();
  setInterval(count, 30000);
})();
"""

esc = html.escape


def n(value: int) -> str:
    return f"{value:,}"


def plural(value: int, one: str, many: str | None = None) -> str:
    return f"{n(value)} {one if value == 1 else many or one + 's'}"


def day_name(d: date, weekday: bool = True) -> str:
    """Sat 21 Nov. Written out, because strftime's day without a leading zero differs between systems."""
    return f"{d:%a} {d.day} {d:%b}" if weekday else f"{d.day} {d:%b}"


def _ceiling(top: int) -> tuple[int, int]:
    """A round axis top at or above the largest value, and the step between its gridlines."""
    for step in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10_000, 25_000, 50_000, 100_000):
        if step * 4 >= max(top, 1):
            return step * 4, step
    return top, max(top // 4, 1)


def column_chart(days: list[tuple[date, dict[str, Any]]]) -> str:
    """Visitors per day: one thin column a day on a single baseline, and the two columns worth naming labelled."""
    width, height, left, right, top, bottom = 760, 230, 40, 12, 18, 26
    plot_w, plot_h = width - left - right, height - top - bottom
    base = top + plot_h
    values = [c["visitors"] for _, c in days]
    axis_top, step = _ceiling(max(values, default=0))
    band = plot_w / max(len(days), 1)
    bar_w = max(2.0, min(24.0, band - 2))  # never thicker than 24, and always a gap between neighbours
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Visitors per day">']
    for tick in range(0, axis_top + 1, step):
        y = base - plot_h * tick / axis_top
        out.append(f'<line x1="{left}" x2="{width - right}" y1="{y:.1f}" y2="{y:.1f}" '
                   f'stroke="var(--{"axis" if tick == 0 else "grid"})" stroke-width="1"/>'
                   f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end">{n(tick)}</text>')
    every = max(1, -(-len(days) // 7))
    peak = max(range(len(values)), key=values.__getitem__) if any(values) else None
    for i, (d, c) in enumerate(days):
        x = left + band * i + (band - bar_w) / 2
        h = plot_h * c["visitors"] / axis_top
        r = min(2.0, bar_w / 2, h)
        y = base - h
        tip = f'{day_name(d)}|{plural(c["visitors"], "visitor")}|{plural(sum(c["views"].values()), "page view")}'
        mark = (f'<path class="bar" d="M{x:.1f},{base} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} '
                f'H{x + bar_w - r:.1f} Q{x + bar_w:.1f},{y:.1f} {x + bar_w:.1f},{y + r:.1f} V{base} Z"/>') if h else ""
        out.append(f'<g class="col">{mark}<rect class="hit" x="{left + band * i:.1f}" y="{top}" width="{band:.1f}" '
                   f'height="{plot_h}" tabindex="0" data-tip="{esc(tip)}"><title>{esc(tip.replace("|", ", "))}</title>'
                   f'</rect></g>')
        if i % every == 0 or i == len(days) - 1:
            out.append(f'<text x="{x + bar_w / 2:.1f}" y="{height - 8}" text-anchor="middle">'
                       f'{day_name(d, weekday=False)}</text>')
        if c["visitors"] and i in (peak, len(days) - 1):
            out.append(f'<text class="value" x="{x + bar_w / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle">'
                       f'{n(c["visitors"])}</text>')
    return "".join(out) + "</svg>"


def ranked(rows: dict[str, int], names: dict[str, str] | None = None, limit: int = 8) -> str:
    """One bar per row on a shared baseline, largest first, the figure at the bar's tip; the tail folds into Other."""
    names = names or {}
    order = sorted(rows.items(), key=lambda kv: (-kv[1], kv[0]))
    if len(order) > limit:
        order = order[:limit - 1] + [("\0other", sum(v for _, v in order[limit - 1:]))]
    if not order:
        return '<p class="muted">Nothing yet.</p>'
    most = max(v for _, v in order)
    items = []
    for key, value in order:
        name = "Other" if key == "\0other" else names.get(key, key)
        items.append(f'<li><span class="name" title="{esc(name)}">{esc(name)}</span><span class="track">'
                     f'<span class="fill" style="width:calc((100% - 5ch) * {value / most:.4f})"></span>'
                     f'<span class="val">{n(value)}</span></span></li>')
    return f'<ol class="rank">{"".join(items)}</ol>'


def _table(head: list[str], rows: list[list[str]]) -> str:
    cells = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return (f'<div class="scroll"><table><thead><tr>{"".join(f"<th>{h}</th>" for h in head)}</tr></thead>'
            f'<tbody>{cells}</tbody></table></div>')


def page(state: dict[str, Any], now: datetime, label: str, span: int | None) -> str:
    today = now.astimezone(TEHRAN).date()
    known = sorted([*state["days"], *state["open"]])
    started = date.fromisoformat(known[0]) if known else today
    first = started if span is None else today - timedelta(days=span - 1)
    days = days_between(state, first, today)
    total = _nothing()
    for _, c in days:
        _merge(total, c)
    views = sum(total["views"].values())
    here = days[-1][1]
    gh = state.get("github", {})
    now_gh = gh.get("now")
    before = gh.get("by_day", {}).get((first - timedelta(days=1)).isoformat())

    def since(key: str) -> str:
        if not now_gh:
            return ""
        return f"{now_gh[key] - before[key]:+,} in this period" if before else "since the first release"

    tiles = [("Page views", n(views), f"{n(sum(here['views'].values()))} today"),
             ("Arrived on a comparison", n(total["shared"]), "by a link that names a server size"),
             ("Link pasted somewhere", n(sum(total["previews"].values())), "posts and chats that drew a preview"),
             ("Price data read directly", n(total["data"]), "prices.json, not through the page")]
    if now_gh:
        tiles += [("GitHub stars", n(now_gh["stars"]), since("stars")),
                  ("Installer downloads", n(now_gh["installer"]), since("installer"))]
    tile_html = "".join(f'<div class="card tile"><span>{esc(a)}</span><b>{b}</b><span>{esc(c)}</span></div>'
                        for a, b, c in tiles)
    daily = _table(["Day", "Visitors", "Price page", "Performance", "Home page", "On a comparison", "Data reads",
                    "Link previews", "Automated", "Your own"],
                   [[day_name(d), n(c["visitors"]), n(c["views"].get("prices", 0)), n(c["views"].get("performance", 0)),
                     n(c["views"].get("home", 0)), n(c["shared"]), n(c["data"]), n(sum(c["previews"].values())),
                     n(c["automated"]), n(c["own"])]
                    for d, c in reversed(days)])
    sizes = sorted(total["sizes"].items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    size_rows = [["{} vCPU, {} GB memory, {} GB disk".format(*s.split("-")), n(v)] for s, v in sizes]
    cards = [
        ("Where visitors came from", ranked(total["sources"], SOURCE_NAMES)),
        ("Countries", ranked(total["countries"], COUNTRIES)),
        ("Devices", ranked(total["devices"], DEVICES)),
        ("Pages viewed", ranked(total["views"], PAGE_NAMES)),
        ("Link pasted into", ranked(total["previews"]) + '<p class="muted" style="margin-top:12px">When someone '
         "pastes the link into a post or a chat, that app fetches the page once to draw its preview. Apple apps are "
         "iMessage and other apps on an iPhone or a Mac.</p>"),
        ("Comparisons people arrived on", (_table(["Server size", "Visitors"], size_rows) if size_rows
                                           else '<p class="muted">Nobody yet.</p>')
         + '<p class="muted" style="margin-top:12px">A visit that starts on a link naming a server size: a comparison '
         "someone shared, or one the visitor came back to.</p>"),
    ]
    if total["countries"].get(""):
        cards[1] = (cards[1][0], cards[1][1] + '<p class="muted" style="margin-top:12px">The country was not '
                    "recorded for the first days of counting.</p>")
    if gh.get("releases"):
        rows = [[esc(r["tag"]), n(r["installer"]), n(r["bundle"])] for r in gh["releases"]]
        note = (f'<p class="muted" style="margin-top:12px">{plural(now_gh["forks"], "fork")}, '
                f'{plural(now_gh["issues"], "open issue")}. A download of install.sh is someone starting an install; '
                "what happens on their server afterwards is never reported back.</p>")
        cards.append(("GitHub releases", _table(["Release", "Installer", "Offline bundle"], rows) + note))
    traffic = {k: v for k, v in gh.get("traffic", {}).items() if first.isoformat() <= k <= today.isoformat()}
    if traffic:
        rows = [[day_name(date.fromisoformat(k)), n(v.get("views_unique", 0)), n(v.get("views", 0)),
                 n(v.get("clones_unique", 0))] for k, v in sorted(traffic.items(), reverse=True)]
        cards.append(("GitHub repository", _table(["Day", "People", "Views", "People who cloned"], rows)))
    card_html = "".join(f'<section class="card"><h2>{esc(t)}</h2>{body}</section>' for t, body in cards)
    links = "".join(f'<a href="{f}"{CURRENT if s == span else ""}>{esc(text)}</a>' for f, text, s in RANGES)
    updated = now.astimezone(TEHRAN)
    notes = [
        f"Counting started on {started.day} {started:%B %Y}. Days are Tehran days.",
        "A visitor is counted once a day. Someone who comes back another day is counted again, because nothing is "
        "kept that could recognise them.",
        f"Left out: {plural(total['automated'], 'automated request')} (crawlers and scripts), and "
        f"{plural(total['own'], 'page view')} of your own. Opening an admin page marks that device and network as you "
        "for the rest of the day.",
        "No cookie is set and no script runs on the public pages. Addresses are logged without their last part, and "
        "the log is emptied every ten minutes. The last 30 minutes are kept, as the day's hashes, for Right now.",
        "The performance page, the submission form and the documentation are counted from 19 December 2026; before, "
        "only the home and price pages were.",
    ]
    if gh.get("error"):
        notes.append(f"GitHub could not be read last time ({esc(gh['error'])}); the figures are from the read before.")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><meta name="color-scheme" content="light dark">
<title>Sarfeh visits</title><style>{STYLE}</style></head>
<body>{HEADER}<main>
{admin_nav("Visits")}
<div class="top"><h1>Sarfeh visits</h1>
<p class="muted">Updated {day_name(updated.date())}, {updated:%H:%M} Tehran time</p></div>
<nav class="ranges" aria-label="Period">{links}</nav>
<div class="lead">
<div class="card hero"><span>Visitors, {esc(label.lower())}</span><b>{n(total["visitors"])}</b>
<span>{plural(here["visitors"], "visitor")} today</span></div>
<div class="tiles">{tile_html}</div>
</div>
<section class="card"><h2>Visitors per day</h2>
<div class="scroll">{column_chart(days)}</div>
<details><summary>Every day as a table</summary><div class="scroll">{daily}</div></details></section>
<div class="grid">{card_html}</div>
<ul class="notes">{"".join(f"<li>{x}</li>" for x in notes)}</ul>
</main>{FOOTER}<script src="panel.js" defer></script></body></html>
"""


LIVE_STYLE = """
.dot { display:inline-block; width:8px; height:8px; border-radius:50%; background:var(--dot); margin-right:8px;
  vertical-align:middle; }
.here-now { color:var(--good); font-weight:700; }
.stale { color:var(--warn); font-weight:700; }
#people th, #people td { text-align:left; } #people td:first-child { white-space:nowrap; }
td.wrap, th.wrap { white-space:normal; min-width:12em; }
.previews { list-style:none; margin:0; padding:0; display:grid; gap:6px; }
"""

LIVE_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><meta name="color-scheme" content="light dark">
<title>Sarfeh right now</title><style>{style}</style></head>
<body>{header}<main>
{nav}
<div class="top"><h1>Right now</h1><p class="muted" id="updated" aria-live="polite">Loading&hellip;</p></div>
<div class="lead">
<div class="card hero"><span>On the site now</span><b id="here">&ndash;</b><span id="here-note">opened a page in the last 5 minutes</span></div>
<div class="tiles">
<div class="card tile"><span>Visitors</span><b id="visitors">&ndash;</b><span>in the last 30 minutes</span></div>
<div class="card tile"><span>Pages opened</span><b id="views">&ndash;</b><span>in the last 30 minutes</span></div>
<div class="card tile"><span>Link pasted somewhere</span><b id="pasted">&ndash;</b><span>previews drawn, last 30 minutes</span></div>
</div></div>
<section class="card"><h2>Visitors each minute, last 30 minutes</h2><div class="scroll" id="minutes"></div></section>
<div class="grid">
<section class="card"><h2>What they are on now</h2><div id="reading"></div></section>
<section class="card"><h2>Where they came from</h2><div id="sources"></div></section>
<section class="card"><h2>Countries</h2><div id="countries"></div></section>
<section class="card"><h2>Devices</h2><div id="devices"></div></section>
</div>
<section class="card"><h2>Each visitor, last 30 minutes</h2><div class="scroll" id="people"></div></section>
<section class="card"><h2>Link previews, last 30 minutes</h2><div id="previews"></div></section>
<ul class="notes">
<li>The pages run no script and set no cookie, so a visitor is seen only when they open a page. "On the site now" is
everyone who opened one in the last 5 minutes; someone still reading a page they opened earlier isn't seen.</li>
<li>Refreshed every 20 seconds while this page is open. A visitor is a row, nothing more: no address, nothing kept
past 30 minutes but the day's counts. You are left out, as on Visits.</li>
</ul>
</main>{footer}<script src="live.js" defer></script></body></html>
"""

# Draws stats/live.json, written every 20 seconds by `stats.py --live`, and reads it again while the page is shown.
# Built with the DOM, never markup: a referrer's host name is the visitors' text, not the panel's.
LIVE_SCRIPT = """
(function () {
  var data = null, failed = false, SVG = "http://www.w3.org/2000/svg";
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }
  function svg(tag, attrs) {
    var e = document.createElementNS(SVG, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }
  function n(v) { return Number(v).toLocaleString("en-US"); }
  function ago(iso) {
    var s = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
    if (s < 45) return "just now";
    if (s < 90) return "a minute ago";
    if (s < 3600) return Math.round(s / 60) + " min ago";
    return Math.round(s / 3600) + " h ago";
  }
  function ranked(box, rows, none) {
    box.textContent = "";
    if (!rows.length) { box.appendChild(el("p", "muted", none)); return; }
    var most = rows[0][1], ol = el("ol", "rank");
    rows.slice(0, 8).forEach(function (r) {
      var li = el("li"), name = el("span", "name", r[0]), track = el("span", "track"), fill = el("span", "fill");
      name.title = r[0];
      fill.style.width = "calc((100% - 5ch) * " + (r[1] / most).toFixed(4) + ")";
      track.appendChild(fill);
      track.appendChild(el("span", "val", n(r[1])));
      li.appendChild(name);
      li.appendChild(track);
      ol.appendChild(li);
    });
    box.appendChild(ol);
  }
  function ceiling(top) {
    var steps = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000];
    for (var i = 0; i < steps.length; i++) if (steps[i] * 4 >= Math.max(top, 1)) return [steps[i] * 4, steps[i]];
    return [top, Math.max(1, Math.floor(top / 4))];
  }
  function chart(box, minutes) {
    var W = 760, H = 200, L = 40, R = 12, T = 18, B = 26, pw = W - L - R, ph = H - T - B, base = T + ph;
    var c = ceiling(Math.max.apply(null, minutes.concat([0]))), top = c[0], step = c[1];
    var s = svg("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Visitors each minute" });
    for (var tick = 0; tick <= top; tick += step) {
      var y = base - ph * tick / top;
      s.appendChild(svg("line", { x1: L, x2: W - R, y1: y, y2: y, stroke: tick ? "var(--grid)" : "var(--axis)", "stroke-width": 1 }));
      var label = svg("text", { x: L - 8, y: y + 4, "text-anchor": "end" });
      label.textContent = n(tick);
      s.appendChild(label);
    }
    var band = pw / minutes.length, bw = Math.max(2, Math.min(24, band - 2));
    minutes.forEach(function (v, i) {
      var x = L + band * i + (band - bw) / 2, h = ph * v / top, y = base - h, r = Math.min(2, bw / 2, h);
      var g = svg("g", { "class": "col" });
      if (h) g.appendChild(svg("path", { "class": "bar", d: "M" + x + "," + base + " V" + (y + r) + " Q" + x + "," + y + " " +
        (x + r) + "," + y + " H" + (x + bw - r) + " Q" + (x + bw) + "," + y + " " + (x + bw) + "," + (y + r) + " V" + base + " Z" }));
      var back = minutes.length - i, hit = svg("rect", { "class": "hit", x: L + band * i, y: T, width: band, height: ph });
      var title = svg("title", {});
      title.textContent = (back === 1 ? "The last minute" : back + " to " + (back - 1) + " minutes ago") + ": " +
        n(v) + (v === 1 ? " visitor" : " visitors");
      hit.appendChild(title);
      g.appendChild(hit);
      s.appendChild(g);
    });
    [[0, "30 min ago"], [10, "20 min ago"], [20, "10 min ago"], [minutes.length - 1, "now"]].forEach(function (p) {
      var t = svg("text", { x: L + band * p[0] + band / 2, y: H - 8, "text-anchor": "middle" });
      t.textContent = p[1];
      s.appendChild(t);
    });
    box.textContent = "";
    box.appendChild(s);
  }
  function people(box, rows) {
    box.textContent = "";
    if (!rows.length) { box.appendChild(el("p", "muted", "Nobody in the last 30 minutes.")); return; }
    var table = el("table"), head = el("tr"), body = el("tbody"), thead = el("thead");
    ["Last page opened", "Pages, in order", "Came from", "Country", "Device", "Arrived on a comparison"].forEach(function (h, i) {
      head.appendChild(el("th", i === 1 ? "wrap" : null, h));
    });
    thead.appendChild(head);
    table.appendChild(thead);
    rows.forEach(function (p) {
      var tr = el("tr"), when = el("td");
      if (p.here) { when.appendChild(el("span", "dot")); when.appendChild(el("span", "here-now", ago(p.last))); }
      else when.textContent = ago(p.last);
      tr.appendChild(when);
      tr.appendChild(el("td", "wrap", p.pages.join(" \u2192 ")));
      tr.appendChild(el("td", null, p.src));
      tr.appendChild(el("td", null, p.country));
      tr.appendChild(el("td", null, p.device));
      tr.appendChild(el("td", null, p.size || "\u2013"));
      body.appendChild(tr);
    });
    table.appendChild(body);
    box.appendChild(table);
  }
  function previews(box, rows) {
    box.textContent = "";
    if (!rows.length) { box.appendChild(el("p", "muted", "None in the last 30 minutes.")); return; }
    var ul = el("ul", "previews");
    rows.forEach(function (p) {
      ul.appendChild(el("li", null, p.app + " drew a preview of the " + p.page.toLowerCase() + " link, " + ago(p.t)));
    });
    box.appendChild(ul);
  }
  // how many are on the site now, beside its tab, as on the admin page; nothing when that can't be read
  function badge(here) {
    var b = document.getElementById("now");
    b.hidden = typeof here !== "number";
    if (b.hidden) return;
    b.textContent = here.toLocaleString("en-US");
    b.title = b.textContent + " in the last 5 minutes";
    b.className = here > 0 ? "badge some" : "badge";
  }
  function render() {
    var up = $("updated");
    badge(data && !failed ? data.here : null);
    if (!data) { up.textContent = failed ? "The live figures could not be read." : "Loading\u2026"; return; }
    var age = (Date.now() - Date.parse(data.at)) / 1000;
    up.textContent = "";
    if (failed || age > 120) {
      up.appendChild(el("span", "stale", failed ? "Couldn't read the latest figures; showing those from " + ago(data.at) + "." :
        "Not refreshed since " + ago(data.at) + ": is sarfeh-stats-live running?"));
    } else {
      up.appendChild(el("span", "dot"));
      up.appendChild(document.createTextNode("Live, refreshed " + ago(data.at)));
    }
    $("here").textContent = n(data.here);
    $("visitors").textContent = n(data.visitors);
    $("views").textContent = n(data.views);
    $("pasted").textContent = n(data.previews.length);
    chart($("minutes"), data.minutes);
    ranked($("reading"), data.reading, "Nobody right now.");
    ranked($("sources"), data.sources, "Nobody in the last 30 minutes.");
    ranked($("countries"), data.countries, "Nobody in the last 30 minutes.");
    ranked($("devices"), data.devices, "Nobody in the last 30 minutes.");
    people($("people"), data.people);
    previews($("previews"), data.previews);
  }
  function load() {
    if (document.hidden) return;
    fetch("live.json", { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { data = d; failed = false; render(); })
      .catch(function () { failed = true; render(); });
  }
  load();
  setInterval(load, 20000);
  setInterval(function () { if (data && !document.hidden) render(); }, 10000);  // "2 min ago" keeps counting
  document.addEventListener("visibilitychange", function () { if (!document.hidden) load(); });
})();
"""


def write_panel(state: dict[str, Any], now: datetime, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    files = {name: page(state, now, label, span) for name, label, span in RANGES}
    files["panel.js"] = SCRIPT
    files["live.html"] = (LIVE_PAGE.replace("{style}", STYLE + LIVE_STYLE).replace("{header}", HEADER)
                          .replace("{nav}", admin_nav("Right now")).replace("{footer}", FOOTER))
    files["live.js"] = LIVE_SCRIPT
    for name, text in files.items():
        _write(out / name, text)


# --------------------------------------------------------------------------- running


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def take_log(log: Path, container: str) -> Path | None:
    """Move the log aside and have nginx start a new one. Returns the file to read, or None when nothing was logged."""
    taken = log.with_name(log.name + ".1")
    if taken.exists():  # a run that was cut short left it: finish that one first
        return taken
    if not log.exists() or log.stat().st_size == 0:
        return None
    log.replace(taken)
    done = subprocess.run(["docker", "exec", container, "nginx", "-s", "reopen"], capture_output=True, timeout=60)
    if done.returncode != 0:
        taken.replace(log)  # nginx still writes to it: put it back for the next run
        raise SystemExit(f"nginx didn't reopen its log: {done.stderr.decode(errors='replace').strip()}")
    time.sleep(1)  # requests that were being written as the log changed hands
    return taken


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=Path.home() / "sarfeh", help="holds logs/, state/ and stats/")
    ap.add_argument("--ingest", type=Path, action="append", default=[],
                    help="also count this log file (nginx's stock format works too), once; it is left in place")
    ap.add_argument("--keep-log", action="store_true", help="don't take the live log this run")
    ap.add_argument("--container", default=CONTAINER, help="the nginx container that writes the log")
    ap.add_argument("--no-github", action="store_true")
    ap.add_argument("--live", action="store_true",
                    help="write stats/live.json (who opened a page in the last minutes) instead, and nothing else")
    ap.add_argument("--every", type=float, default=0,
                    help="with --live: write it again every this many seconds, until stopped")
    args = ap.parse_args()

    if args.live:
        while True:
            try:
                write_live(args.dir, datetime.now(UTC))
            except (OSError, ValueError) as exc:  # a state file being replaced, a full disk: try again next time
                print(f"live view not written: {type(exc).__name__}: {exc}", flush=True)
            if args.every <= 0:
                return 0
            time.sleep(args.every)

    state_file = args.dir / "state" / "stats.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else new_state()
    counted = 0
    for extra in args.ingest:
        with extra.open(encoding="utf-8", errors="replace") as f:
            counted += ingest(state, f)
    taken = None if args.keep_log else take_log(args.dir / "logs" / "access.log", args.container)
    if taken is not None:
        with taken.open(encoding="utf-8", errors="replace") as f:
            counted += ingest(state, f)
    now = datetime.now(UTC)
    close_days(state, now.astimezone(TEHRAN).date())
    prune_recent(state, now)
    if not args.no_github:
        token_file = args.dir / "state" / "github-token"
        read_github(state, now, token_file.read_text(encoding="utf-8").strip() if token_file.exists() else None)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    _write(state_file, json.dumps(state, ensure_ascii=False, separators=(",", ":")))
    if taken is not None:
        taken.unlink()  # only once its counts are saved
    write_panel(state, now, args.dir / "stats")
    print(f"counted {counted} requests; {len(state['days'])} days closed, {len(state['open'])} open")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
