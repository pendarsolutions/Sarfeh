"""Write performance.json, the data of the website's performance page (pendarsolutions.ir/sarfeh/performance/).

    python scripts/build_performance_page.py RESULTS_DIR [RESULTS_DIR ...] --out site/public/performance.json

Each RESULTS_DIR holds sarfeh-bench.sh results (any number of servers). Only servers listed in
deploy/sarfeh-site/performance-servers.json are shown, with what that file says about how each was obtained. Every
figure is the median of all runs and its bad end (scripts/bench_summary.py), in Persian and English, so the page
does no arithmetic. A place that never answered a ping gets a figure with no_answer: true and no numbers.
scripts/update_performance.sh fetches the results from the test servers and runs this.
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

#: summary figure -> (group, Persian name, English name). Figures not here aren't shown.
NAMES = {
    "CPU taken by the host, at rest": ("steal", "پردازنده‌ای که میزبان می‌گیرد", "CPU taken by the host"),
    "CPU, one core": ("cpu", "پردازنده، یک هسته", "CPU, one core"),
    "CPU, all cores": ("cpu", "پردازنده، همه هسته‌ها", "CPU, all cores"),
    "Memory read": ("memory", "خواندن از حافظه", "Memory read"),
    "Memory write": ("memory", "نوشتن در حافظه", "Memory write"),
    "Disk random read (4k)": ("disk", "خواندن پراکنده دیسک (4k)", "Disk random read (4k)"),
    "Disk random write (4k)": ("disk", "نوشتن پراکنده دیسک (4k)", "Disk random write (4k)"),
    "Disk sequential read": ("disk", "خواندن پشت‌سرهم دیسک", "Disk sequential read"),
    "Disk sequential write": ("disk", "نوشتن پشت‌سرهم دیسک", "Disk sequential write"),
    "Confirmed write, slowest 1%": ("disk", "نوشتن تأییدشده، کندترین ۱٪", "Confirmed write, slowest 1%"),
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
}
UNITS = {"%": ("٪", "%"), "ms": ("میلی‌ثانیه", "ms"), "Mbit/s": ("مگابیت بر ثانیه", "Mbit/s"),
         "events/s": ("رویداد بر ثانیه", "events/s"), "MiB/s": ("مبی‌بایت بر ثانیه", "MiB/s"), "IOPS": ("IOPS", "IOPS"), "MB/s": ("مگابایت بر ثانیه", "MB/s")}
MORE_IS_BETTER = {"cpu": True, "memory": True, "download": True}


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
            more = MORE_IS_BETTER.get(group, False) or name.startswith("Disk") and "Confirmed" not in name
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
        out.append({**{k: about[k] for k in ("label", "provider_id", "name_fa", "name_en", "cpus", "memory_gb",
                                             "how_fa", "how_en")},
                    "first": s["first"], "last": s["last"], "runs": s["runs"],
                    "groups": sorted({f["group"] for f in figures}), "figures": figures})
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
