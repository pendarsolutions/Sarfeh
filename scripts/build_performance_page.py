"""Write performance.json, the data of the website's performance page (pendarsolutions.ir/sarfeh/performance/).

    python scripts/build_performance_page.py RESULTS_DIR [RESULTS_DIR ...] --out site/public/performance.json

Each RESULTS_DIR holds sarfeh-bench.sh results (any number of servers). Only servers listed in
deploy/sarfeh-site/performance-servers.json are shown, with what that file says about how each was obtained. Every
figure is the median of all runs and its bad end (scripts/bench_summary.py), in Persian and English, so the page
does no arithmetic. A place that never answered a ping gets a figure with no_answer: true and no numbers.
What that file says about the test itself goes to the page as it is: finished (the test has ended, so the dates and
figures are final), paid_by, in_use and report. scripts/update_performance.sh fetches the results from the test
servers and runs this.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from bench_summary import load, summarize  # noqa: E402

SERVERS = ROOT / "deploy" / "sarfeh-site" / "performance-servers.json"
#: who paid for a test server: Pendar, or the provider (a credit it gave)
PAID_BY = {"pendar", "provider"}

#: summary figure -> (group, Persian name, English name). Figures not here aren't shown.
NAMES = {
    "CPU taken by the host, at rest": ("steal", "پردازنده‌ای که میزبان می‌گیرد", "CPU taken by the host"),
    "CPU, one core": ("cpu", "پردازنده، یک هسته", "CPU, one core"),
    "CPU, all cores": ("cpu", "پردازنده، همه هسته‌ها", "CPU, all cores"),
    "CPU, slowest second": ("cpu", "کندترین ثانیه، نسبت به ثانیه معمول", "Slowest second, against a usual one"),
    "Memory read": ("memory", "خواندن از حافظه", "Memory read"),
    "Memory write": ("memory", "نوشتن در حافظه", "Memory write"),
    "Encryption (AES-256-GCM)": ("crypto", "رمز کردن داده‌ها (AES-256-GCM)", "Encrypting data (AES-256-GCM)"),
    "Signatures (ECDSA P-256)": ("crypto", "امضای اتصال‌های تازه (ECDSA P-256)", "Signing new connections (ECDSA P-256)"),
    "Disk random read (4k)": ("disk", "خواندن پراکنده دیسک (4k)", "Disk random read (4k)"),
    "Disk random write (4k)": ("disk", "نوشتن پراکنده دیسک (4k)", "Disk random write (4k)"),
    "Disk sequential read": ("disk", "خواندن پشت‌سرهم دیسک", "Disk sequential read"),
    "Disk sequential write": ("disk", "نوشتن پشت‌سرهم دیسک", "Disk sequential write"),
    "Confirmed write, slowest 1%": ("disk", "نوشتن تأییدشده، کندترین ۱٪", "Confirmed write, slowest 1%"),
    "Disk database-like mix (4k)": ("disk", "کار ترکیبی شبیه پایگاه داده (4k)", "Database-like mix (4k)"),
    "Disk database-like mix, slowest 1%": ("disk", "کار ترکیبی شبیه پایگاه داده، کندترین ۱٪",
                                           "Database-like mix, slowest 1%"),
    "DNS, a popular name": ("dns", "نامی پرطرفدار (www.google.com)", "A popular name (www.google.com)"),
    "DNS, a new name": ("dns", "نامی که تازه باید پیدا شود", "A name it must look up"),
    "Ping TCI (DNS)": ("latency_iran", "مخابرات (DNS)", "TCI (DNS)"),
    "Ping Shatel (DNS)": ("latency_iran", "شاتل (DNS)", "Shatel (DNS)"),
    "Ping Shecan (DNS)": ("latency_iran", "شکن (DNS)", "Shecan (DNS)"),
    "Ping Electro (DNS)": ("latency_iran", "الکترو (DNS)", "Electro (DNS)"),
    "Ping Aparat": ("latency_iran", "آپارات", "Aparat"),
    "Ping Digikala": ("latency_iran", "دیجی‌کالا", "Digikala"),
    "Ping Snapp": ("latency_iran", "اسنپ", "Snapp"),
    "Ping Cloudflare (outside Iran)": ("latency_outside", "Cloudflare", "Cloudflare"),
    "Ping Google (outside Iran)": ("latency_outside", "Google", "Google"),
    "Download ArvanCloud mirror (Iran)": ("download", "از میرور ابرآروان (داخل ایران)", "From ArvanCloud's mirror (Iran)"),
    "Download IranServer mirror (Iran)": ("download", "از میرور ایران‌سرور (داخل ایران)", "From IranServer's mirror (Iran)"),
    "Download Cloudflare (outside Iran)": ("download", "از Cloudflare (خارج از ایران)", "From Cloudflare (outside Iran)"),
    "Upload Cloudflare (outside Iran)": ("upload", "به Cloudflare (خارج از ایران)", "To Cloudflare (outside Iran)"),
}
#: services a deployment needs (sarfeh-bench.sh's SITES), in the page's order -> (Persian name, English name)
SITES = {
    "GitHub": ("GitHub", "GitHub"),
    "GitHub files (raw)": ("فایل‌های GitHub (raw)", "GitHub files (raw)"),
    "GitHub containers (ghcr.io)": ("ایمیج‌های GitHub (ghcr.io)", "GitHub images (ghcr.io)"),
    "Docker Hub": ("Docker Hub", "Docker Hub"),
    "PyPI (Python)": ("PyPI (پایتون)", "PyPI (Python)"),
    "npm (Node.js)": ("npm (Node.js)", "npm (Node.js)"),
    "Go modules": ("ماژول‌های Go", "Go modules"),
    "Google": ("Google", "Google"),
    "Ubuntu archive": ("مخزن Ubuntu", "Ubuntu archive"),
    "Let's Encrypt": ("Let's Encrypt", "Let's Encrypt"),
    "Hugging Face": ("Hugging Face", "Hugging Face"),
}
UNITS = {"%": ("٪", "%"), "ms": ("میلی‌ثانیه", "ms"), "Mbit/s": ("مگابیت بر ثانیه", "Mbit/s"),
         "events/s": ("رویداد بر ثانیه", "events/s"), "MiB/s": ("مبی‌بایت بر ثانیه", "MiB/s"), "IOPS": ("IOPS", "IOPS"),
         "MB/s": ("مگابایت بر ثانیه", "MB/s"), "signs/s": ("امضا بر ثانیه", "signatures/s")}


def build(paths: list[Path], servers_file: Path = SERVERS, now: datetime | None = None) -> dict:
    known = {s["label"]: s for s in json.loads(servers_file.read_text(encoding="utf-8"))["servers"]}
    summary = summarize(load(paths))["servers"]
    out = []
    for label, about in known.items():
        s = summary.get(label)
        if s is None:
            continue
        figures = []
        for name, f in s["figures"].items():
            if name not in NAMES:
                continue
            group, fa, en = NAMES[name]
            more = f["more_is_better"]
            figures.append({"group": group, "name_fa": fa, "name_en": en, "unit_fa": UNITS[f["unit"]][0],
                            "unit_en": UNITS[f["unit"]][1], "median": f["median"], "bad_end": f["bad_end"],
                            "runs": f["runs"], "more_is_better": more})
        # a place that never answered a ping has no time to show, only its loss: shown as "no answer", not left out
        for name, (group, fa, en) in NAMES.items():
            loss = s["figures"].get("Packet loss " + name.removeprefix("Ping "))
            if name.startswith("Ping ") and name not in s["figures"] and loss and loss["median"] >= 100:
                figures.append({"group": group, "name_fa": fa, "name_en": en, "unit_fa": UNITS["ms"][0],
                                "unit_en": UNITS["ms"][1], "median": None, "bad_end": None, "runs": loss["runs"],
                                "more_is_better": False, "no_answer": True})
        # each service: in what share of the checks it worked, what usually happened, and the time when it worked
        sites = [{"name_fa": fa, "name_en": en, "checks": v["checks"], "ok_percent": v["ok_percent"],
                  "usual": v["usual"], "through_proxy": v["through_proxy"],
                  "median": v["time_ms"]["median"] if v["time_ms"] else None,
                  "bad_end": v["time_ms"]["bad_end"] if v["time_ms"] else None}
                 for name, (fa, en) in SITES.items() if (v := s.get("sites", {}).get(name))]
        groups = {f["group"] for f in figures} | ({"sites"} if sites else set())
        if about.get("paid_by") not in PAID_BY | {None}:
            raise ValueError(f"{label}: paid_by is {about['paid_by']!r}, not one of {sorted(PAID_BY)}")
        test = {"finished": bool(about.get("finished")), "in_use": bool(about.get("in_use")),
                **{k: about[k] for k in ("paid_by", "report") if about.get(k)}}
        out.append({**{k: about[k] for k in ("label", "provider_id", "name_fa", "name_en", "cpus", "memory_gb",
                                             "how_fa", "how_en")}, **test,
                    "first": s["first"], "last": s["last"], "runs": s["runs"],
                    "groups": sorted(groups), "figures": figures, "sites": sites})
    return {"schema": 1, "generated_at": (now or datetime.now(UTC)).isoformat(timespec="seconds"), "servers": out}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    data = build(args.paths)
    args.out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {args.out}: " + ", ".join(f"{s['label']} ({s['runs']} runs)" for s in data["servers"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
