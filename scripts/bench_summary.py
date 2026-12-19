"""Combine many runs of sarfeh-bench.sh into one line per server: the typical value and how much it varied.

    python scripts/bench_summary.py results/                 # a table, one column per server label
    python scripts/bench_summary.py results/ --json out.json # the same figures, for the price page
    python scripts/bench_summary.py results/ --entry parspack # an entry for data/seeds/performance.json
                                                             # (add --sku or --product-family for one plan)

A server is judged on a week of runs at different hours, never on one: one run says more about the neighbours that
hour than about the provider. For each figure this gives the median, and the bad end of the week (the 10th
percentile where more is better, the 90th where less is better), so a provider that is fast but unreliable shows it.
Quick runs (--quick) only check the script and are left out. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

#: (path in a result, name, unit, more is better)
FIGURES = [
    ("cpu.single_core_events_per_s", "CPU, one core", "events/s", True),
    ("cpu.all_cores_events_per_s", "CPU, all cores", "events/s", True),
    ("cpu.all_cores_slowest_second_percent", "CPU, slowest second", "%", True),
    ("memory.write_mib_per_s", "Memory write", "MiB/s", True),
    ("memory.read_mib_per_s", "Memory read", "MiB/s", True),
    ("crypto.aes_256_gcm_mb_per_s", "Encryption (AES-256-GCM)", "MB/s", True),
    ("crypto.ecdsa_p256_signs_per_s", "Signatures (ECDSA P-256)", "signs/s", True),
    ("disk.random_read_4k.iops", "Disk random read (4k)", "IOPS", True),
    ("disk.random_write_4k.iops", "Disk random write (4k)", "IOPS", True),
    ("disk.sequential_read_1m.mb_per_s", "Disk sequential read", "MB/s", True),
    ("disk.sequential_write_1m.mb_per_s", "Disk sequential write", "MB/s", True),
    ("disk.confirmed_write_4k.sync_ms_p99", "Confirmed write, slowest 1%", "ms", False),
    ("disk.mixed_70_30_4k.iops", "Disk database-like mix (4k)", "IOPS", True),
    ("disk.mixed_70_30_4k.latency_ms_p99", "Disk database-like mix, slowest 1%", "ms", False),
    ("dns.popular_name_ms", "DNS, a popular name", "ms", False),
    ("dns.new_name_ms", "DNS, a new name", "ms", False),
    ("steal_percent.at_rest", "CPU taken by the host, at rest", "%", False),
    ("steal_percent.during_tests", "CPU taken by the host, under load", "%", False),
]


def load(paths: list[Path], include_quick: bool = False) -> dict[str, list[dict[str, Any]]]:
    """Results by label. A file that isn't a result of this script is skipped with a note."""
    runs: dict[str, list[dict[str, Any]]] = {}
    files = [f for p in paths for f in (sorted(p.glob("*.json")) if p.is_dir() else [p])]
    for f in files:
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"skipped {f}: {exc}", file=sys.stderr)
            continue
        if not isinstance(r, dict) or r.get("schema") != 1:
            print(f"skipped {f}: not a sarfeh-bench result", file=sys.stderr)
            continue
        if r.get("quick") and not include_quick:
            continue
        runs.setdefault(r.get("label") or "(no label)", []).append(r)
    return runs


def pick(result: dict[str, Any], path: str) -> float | None:
    value: Any = result
    for key in path.split("."):
        value = value.get(key) if isinstance(value, dict) else None
    return float(value) if isinstance(value, (int, float)) else None


def percentile(values: list[float], q: float) -> float:
    s = sorted(values)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def spread(values: list[float], more_is_better: bool) -> dict[str, Any] | None:
    if not values:
        return None
    med = statistics.median(values)
    bad = percentile(values, 0.10 if more_is_better else 0.90)
    return {"runs": len(values), "median": round(med, 3), "bad_end": round(bad, 3),
            "min": round(min(values), 3), "max": round(max(values), 3)}


def figures(network_rows: list[tuple[str, str, str, bool, list[float]]], runs: list[dict[str, Any]]):
    for path, name, unit, more in FIGURES:
        yield name, unit, more, spread([v for r in runs if (v := pick(r, path)) is not None], more)
    yield from ((name, unit, more, spread(values, more)) for name, _, unit, more, values in network_rows)


def network(runs: list[dict[str, Any]]) -> list[tuple[str, str, str, bool, list[float]]]:
    """Each latency target and download source as figures of its own. A ping that got no answer counts as lost; one
    the machine wasn't allowed to send (not_permitted) isn't counted at all."""
    latency: dict[str, list[float]] = {}
    loss: dict[str, list[float]] = {}
    speed: dict[str, list[float]] = {}
    upload: dict[str, list[float]] = {}
    for r in runs:
        net = r.get("network") or {}
        for x in net.get("latency", []):
            if x.get("not_permitted"):
                continue  # this machine may not ping (a container): not measured, not lost
            loss.setdefault(x["name"], []).append(float(x.get("loss_percent", 100.0)))
            if x.get("answered") and x.get("avg_ms") is not None:
                latency.setdefault(x["name"], []).append(float(x["avg_ms"]))
        for x in net.get("download", []):
            # a failed download is a real result: the speed you'd have got was nothing
            speed.setdefault(x["name"], []).append(float(x["megabits_per_s"]) if x.get("ok") else 0.0)
        for x in net.get("upload", []):
            upload.setdefault(x["name"], []).append(float(x["megabits_per_s"]) if x.get("ok") else 0.0)
    rows = [(f"Ping {k}", k, "ms", False, v) for k, v in latency.items()]
    rows += [(f"Packet loss {k}", k, "%", False, v) for k, v in loss.items() if any(v)]
    rows += [(f"Download {k}", k, "Mbit/s", True, v) for k, v in speed.items()]
    rows += [(f"Upload {k}", k, "Mbit/s", True, v) for k, v in upload.items()]
    return rows


def sites(runs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each service a deployment needs: in what share of the checks it worked, what usually happened, and how long a
    small request took when it worked. "through_proxy": the server's DNS sent it, with many others, to one address."""
    seen: dict[str, dict[str, Any]] = {}
    for r in sorted(runs, key=lambda r: r.get("started", "")):
        for x in (r.get("network") or {}).get("sites", []):
            s = seen.setdefault(x["name"], {"statuses": {}, "ms": [], "proxied": 0})
            s["statuses"][x["status"]] = s["statuses"].get(x["status"], 0) + 1
            if x["status"] == "ok" and x.get("ms") is not None:
                s["ms"].append(float(x["ms"]))
            s["proxied"] += bool(x.get("shared_address"))
            s["last"] = x["status"]
    out = {}
    for name, s in seen.items():
        checks = sum(s["statuses"].values())
        out[name] = {"checks": checks, "ok_percent": round(100 * s["statuses"].get("ok", 0) / checks, 1),
                     # ties go to the latest, so a service that just changed shows its new state
                     "usual": max(s["statuses"], key=lambda k: (s["statuses"][k], k == s["last"])),
                     "statuses": s["statuses"], "through_proxy": s["proxied"] * 2 > checks,
                     "time_ms": spread(s["ms"], False)}
    return out


def summarize(runs_by_label: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    out: dict[str, Any] = {"schema": 1, "servers": {}}
    for label, runs in sorted(runs_by_label.items()):
        starts = sorted(r.get("started", "") for r in runs)
        last = max(runs, key=lambda r: r.get("started", ""))
        out["servers"][label] = {
            "runs": len(runs), "first": starts[0], "last": starts[-1], "server": last.get("server"),
            "figures": {name: {"unit": unit, "more_is_better": more, **s}
                        for name, unit, more, s in figures(network(runs), runs) if s},
            "sites": sites(runs),
        }
    return out


def table(summary: dict[str, Any]) -> str:
    servers = summary["servers"]
    labels = list(servers)
    names: list[tuple[str, str]] = []
    for s in servers.values():
        for name, f in s["figures"].items():
            if (name, f["unit"]) not in names:
                names.append((name, f["unit"]))
    head = "| | " + " | ".join(labels) + " |\n|---|" + "---|" * len(labels)
    runs = "| Runs | " + " | ".join(f"{servers[x]['runs']} ({servers[x]['first'][:10]} – {servers[x]['last'][:10]})"
                                    for x in labels) + " |"
    lines = [head, runs]
    for name, unit in names:
        cells = []
        for x in labels:
            f = servers[x]["figures"].get(name)
            cells.append("–" if f is None else f"{f['median']:,.1f} (bad end {f['bad_end']:,.1f})")
        lines.append(f"| {name} ({unit}) | " + " | ".join(cells) + " |")
    for site in dict.fromkeys(n for s in servers.values() for n in s.get("sites", {})):
        cells = []
        for x in labels:
            v = servers[x].get("sites", {}).get(site)
            cells.append("–" if v is None else f"{v['ok_percent']:,.0f}% worked, usually {v['usual']}"
                         + (", through a proxy" if v["through_proxy"] else ""))
        lines.append(f"| Reach {site} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n\nEach cell: the median of every run, and in brackets the bad end of the week " \
                              "(the 10th percentile where more is better, the 90th where less is better).\n"


def catalog_entry(label: str, server: dict[str, Any], provider_id: str, match: dict[str, str]) -> dict[str, Any]:
    """One server's week as an entry of data/seeds/performance.json, which comparisons read
    (packages/pricing_engine/performance.py). The typical value of each figure, except CPU steal, where the bad end
    of the week is what shows an oversold host."""
    f = server["figures"]

    def median(name: str) -> float | None:
        return f[name]["median"] if name in f else None

    cpus = (server.get("server") or {}).get("cpus") or 0
    all_cores = median("CPU, all cores")
    memory_mb = (server.get("server") or {}).get("memory_mb")
    return {
        "id": f"pendar-{label}-{server['last'][:10]}", "source": "pendar", "provider_id": provider_id, "match": match,
        "label": label, "runs": server["runs"], "period": {"first": server["first"], "last": server["last"]},
        "tested_size": {"cpu": cpus, "ram_gb": round(memory_mb / 1024) if memory_mb else None},
        "figures": {
            "cpu_single_core": median("CPU, one core"),
            "cpu_all_cores_per_vcpu": round(all_cores / cpus, 3) if all_cores and cpus else None,
            "disk_random_write_iops": median("Disk random write (4k)"),
            "disk_confirmed_write_p99_ms": median("Confirmed write, slowest 1%"),
            "steal_bad_end_percent": f["CPU taken by the host, at rest"]["bad_end"]
            if "CPU taken by the host, at rest" in f else None,
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+", type=Path, help="result files, or folders of them")
    ap.add_argument("--json", type=Path, help="also write the summary as JSON here")
    ap.add_argument("--include-quick", action="store_true", help="count quick runs too (only to try this out)")
    ap.add_argument("--entry", metavar="PROVIDER_ID", help="print an entry for data/seeds/performance.json instead")
    ap.add_argument("--sku", help="with --entry: the plan tested")
    ap.add_argument("--product-family", help="with --entry: the product family tested, for providers without plans")
    args = ap.parse_args(argv)
    runs = load(args.paths, args.include_quick)
    if not runs:
        print("no results to summarize", file=sys.stderr)
        return 1
    s = summarize(runs)
    if args.entry:
        if len(s["servers"]) != 1:
            print(f"--entry needs the results of one server; these have {len(s['servers'])}", file=sys.stderr)
            return 1
        match = {"sku": args.sku} if args.sku else {"product_family": args.product_family} if args.product_family else {}
        (label, server), = s["servers"].items()
        print(json.dumps(catalog_entry(label, server, args.entry, match), ensure_ascii=False, indent=2))
        return 0
    if args.json:
        args.json.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.write(table(s))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
