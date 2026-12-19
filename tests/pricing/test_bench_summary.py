"""Server test results combined into one line per server: the typical value, and the bad end of the week."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).parents[2]
spec = importlib.util.spec_from_file_location("bench_summary", ROOT / "scripts" / "bench_summary.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def result(label, started, single, steal=0.5, sync=2.0, ping=1.0, answered=True, download=300.0, ok=True, quick=False):
    """A result as sarfeh-bench.sh writes it, with the figures these tests look at."""
    return {"schema": 1, "script_version": 1, "label": label, "quick": quick, "started": started,
            "server": {"cpus": 2, "memory_mb": 3900},
            "cpu": {"single_core_events_per_s": single, "all_cores_events_per_s": single * 2, "threads": 2},
            "steal_percent": {"at_rest": steal, "during_tests": steal * 2},
            "disk": {"confirmed_write_4k": {"iops": 900, "latency_ms_p99": 1.0, "sync_ms_p99": sync}},
            "network": {"latency": [{"name": "TCI (DNS)", "host": "217.218.155.155", "answered": answered,
                                     "avg_ms": ping if answered else None, "loss_percent": 0.0 if answered else 100.0}],
                        "download": [{"name": "Cloudflare (outside Iran)", "ok": ok,
                                      "megabits_per_s": download if ok else None}]}}


def write(folder, runs):
    folder.mkdir(exist_ok=True)
    for i, r in enumerate(runs):
        (folder / f"{i:03}-{r['label']}.json").write_text(json.dumps(r), encoding="utf-8")


def test_a_week_of_runs_gives_the_median_and_the_bad_end(tmp_path):
    # ten runs: mostly 400, but two slow hours, as a busy neighbour would cause
    singles = [400, 410, 395, 405, 120, 402, 398, 130, 401, 399]
    write(tmp_path, [result("a", f"2026-12-0{1 + i % 7}T{i:02}:00:00Z", s, steal=0.5 if s > 200 else 30)
                     for i, s in enumerate(singles)])
    s = bench.summarize(bench.load([tmp_path]))["servers"]["a"]
    cpu = s["figures"]["CPU, one core"]
    assert s["runs"] == 10 and cpu["median"] == 399.5
    assert cpu["bad_end"] < 200  # the slow hours show, where a single average would hide them
    steal = s["figures"]["CPU taken by the host, at rest"]
    assert steal["median"] == 0.5 and steal["bad_end"] == 30  # less is better: the bad end is the high one


def test_a_failed_download_counts_as_nothing_and_an_unanswered_ping_as_lost(tmp_path):
    write(tmp_path, [result("a", "2026-12-01T00:00:00Z", 400, download=200),
                     result("a", "2026-12-01T03:00:00Z", 400, ok=False, answered=False),
                     result("a", "2026-12-01T06:00:00Z", 400, download=300, ping=3.0)])
    f = bench.summarize(bench.load([tmp_path]))["servers"]["a"]["figures"]
    assert f["Download Cloudflare (outside Iran)"]["min"] == 0.0
    assert f["Download Cloudflare (outside Iran)"]["median"] == 200
    assert f["Ping TCI (DNS)"]["runs"] == 2 and f["Packet loss TCI (DNS)"]["max"] == 100.0


def test_a_ping_the_machine_may_not_send_is_not_counted_as_lost(tmp_path):
    # a container without the raw-socket permission: "ping: Operation not permitted" (PaastaCloud, 2026-12-19)
    refused = result("a", "2026-12-01T00:00:00Z", 400)
    refused["network"]["latency"] = [{"name": "TCI (DNS)", "host": "217.218.155.155", "answered": False,
                                      "not_permitted": True, "avg_ms": None, "loss_percent": None}]
    write(tmp_path, [refused])
    f = bench.summarize(bench.load([tmp_path]))["servers"]["a"]["figures"]
    assert "Ping TCI (DNS)" not in f and "Packet loss TCI (DNS)" not in f


def test_quick_runs_and_other_files_are_left_out(tmp_path, capsys):
    write(tmp_path, [result("a", "2026-12-01T00:00:00Z", 400), result("a", "2026-12-01T01:00:00Z", 10, quick=True)])
    (tmp_path / "notes.json").write_text('{"hello": 1}', encoding="utf-8")
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    runs = bench.load([tmp_path])
    assert len(runs["a"]) == 1 and "not a sarfeh-bench result" in capsys.readouterr().err
    assert len(bench.load([tmp_path], include_quick=True)["a"]) == 2


def test_the_table_puts_servers_side_by_side(tmp_path, capsys):
    write(tmp_path, [result("arvancloud-2-4-50", "2026-12-01T00:00:00Z", 400),
                     result("mobinhost-2-4-50", "2026-12-02T00:00:00Z", 350)])
    out = tmp_path / "summary.json"
    assert bench.main([str(tmp_path), "--json", str(out)]) == 0
    text = capsys.readouterr().out
    assert "| | arvancloud-2-4-50 | mobinhost-2-4-50 |" in text
    assert "| CPU, one core (events/s) | 400.0 (bad end 400.0) | 350.0 (bad end 350.0) |" in text
    assert set(json.loads(out.read_text(encoding="utf-8"))["servers"]) == {"arvancloud-2-4-50", "mobinhost-2-4-50"}
    assert bench.main([str(tmp_path / "nothing-here")]) == 1


def test_a_week_becomes_an_entry_the_comparisons_read(tmp_path, capsys):
    write(tmp_path, [result("parspack-2-4-50", f"2026-12-0{d}T00:00:00Z", 400 + d, steal=0.5 + d) for d in range(1, 8)])
    assert bench.main([str(tmp_path), "--entry", "parspack"]) == 0
    entry = json.loads(capsys.readouterr().out)
    assert (entry["source"], entry["provider_id"], entry["match"], entry["runs"]) == ("pendar", "parspack", {}, 7)
    f = entry["figures"]
    assert f["cpu_single_core"] == 404 and f["cpu_all_cores_per_vcpu"] == 404  # all cores 808 on 2 vCPUs
    assert f["disk_confirmed_write_p99_ms"] == 2.0 and f["steal_bad_end_percent"] == 6.9  # steal: the bad end (90th percentile)
    assert bench.main([str(tmp_path), "--entry", "parspack", "--sku", "PP-2"]) == 0
    assert json.loads(capsys.readouterr().out)["match"] == {"sku": "PP-2"}
    write(tmp_path, [result("other", "2026-12-01T00:00:00Z", 300)])
    assert bench.main([str(tmp_path), "--entry", "parspack"]) == 1  # two servers: which one?


def site(name, status, ms=None, shared=False):
    return {"name": name, "status": status, "ms": ms, "shared_address": shared}


def test_each_service_says_how_often_it_worked_what_usually_happened_and_how_it_was_reached(tmp_path):
    checks = [  # Docker Hub refused twice then let through once; GitHub always through one shared address
        [site("Docker Hub", "refused"), site("GitHub", "ok", 300.0, shared=True)],
        [site("Docker Hub", "refused"), site("GitHub", "ok", 500.0, shared=True)],
        [site("Docker Hub", "ok", 900.0), site("GitHub", "ok", 400.0, shared=True)],
        [site("Docker Hub", "refused"), site("GitHub", "no_answer")],
    ]
    runs = [{"schema": 1, "label": "a", "started": f"2026-12-14T0{i}:00:00Z", "network": {"sites": c}}
            for i, c in enumerate(checks)]
    write(tmp_path, runs)
    s = bench.summarize(bench.load([tmp_path]))["servers"]["a"]["sites"]
    assert (s["Docker Hub"]["ok_percent"], s["Docker Hub"]["usual"], s["Docker Hub"]["checks"]) == (25.0, "refused", 4)
    assert s["Docker Hub"]["time_ms"]["median"] == 900.0  # the time counts only the checks that worked
    assert s["GitHub"]["ok_percent"] == 75.0 and s["GitHub"]["usual"] == "ok" and s["GitHub"]["through_proxy"] is True
    assert s["GitHub"]["statuses"] == {"ok": 3, "no_answer": 1}


def test_a_tie_between_what_happened_goes_to_the_latest(tmp_path):
    runs = [{"schema": 1, "label": "a", "started": f"2026-12-14T0{i}:00:00Z",
             "network": {"sites": [site("Docker Hub", status, 600.0 if status == "ok" else None)]}}
            for i, status in enumerate(["refused", "ok"])]
    write(tmp_path, runs)
    assert bench.summarize(bench.load([tmp_path]))["servers"]["a"]["sites"]["Docker Hub"]["usual"] == "ok"


def test_new_figures_know_which_way_is_better(tmp_path):
    r = result("a", "2026-12-14T00:00:00Z", 400)
    r["disk"]["mixed_70_30_4k"] = {"iops": 1200.0, "latency_ms_p99": 79.0}
    r["dns"] = {"popular_name_ms": 0.8, "new_name_ms": 90.0}
    r["crypto"] = {"aes_256_gcm_mb_per_s": 1600.0, "ecdsa_p256_signs_per_s": 29000.0}
    r["cpu"]["all_cores_slowest_second_percent"] = 92.5
    r["network"]["upload"] = [{"name": "Cloudflare (outside Iran)", "ok": False, "megabits_per_s": None}]
    write(tmp_path, [r])
    f = bench.summarize(bench.load([tmp_path]))["servers"]["a"]["figures"]
    more = {name: f[name]["more_is_better"] for name in (
        "Disk database-like mix (4k)", "Disk database-like mix, slowest 1%", "DNS, a new name",
        "Encryption (AES-256-GCM)", "CPU, slowest second", "Upload Cloudflare (outside Iran)")}
    assert more == {"Disk database-like mix (4k)": True, "Disk database-like mix, slowest 1%": False,
                    "DNS, a new name": False, "Encryption (AES-256-GCM)": True, "CPU, slowest second": True,
                    "Upload Cloudflare (outside Iran)": True}
    assert f["Upload Cloudflare (outside Iran)"]["median"] == 0.0  # a failed upload is a speed of nothing
