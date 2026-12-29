"""scripts/build_performance_page.py: the performance page's data."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import build_performance_page as bp  # noqa: E402


def result(label: str, started: str, outside_answered: bool) -> dict:
    def ping(name: str, answered: bool, ms: float) -> dict:
        return {"name": name, "answered": answered, "avg_ms": ms if answered else None,
                "loss_percent": 0.0 if answered else 100.0}

    return {"schema": 1, "label": label, "started": started,
            "network": {"latency": [ping("TCI (DNS)", True, 1.1),
                                    ping("Cloudflare (outside Iran)", outside_answered, 80.0)]}}


def servers_file(tmp: Path, labels: list[str]) -> Path:
    about = {"provider_id": "p", "name_fa": "پ", "name_en": "P", "cpus": 2, "memory_gb": 4, "how_fa": "", "how_en": ""}
    p = tmp / "servers.json"
    p.write_text(json.dumps({"servers": [{"label": x, **about} for x in labels]}), encoding="utf-8")
    return p


def test_a_place_that_never_answered_is_shown_as_no_answer(tmp_path: Path) -> None:
    res = tmp_path / "results"
    res.mkdir()
    for i, (label, answered) in enumerate([("open", True), ("open", True), ("closed", False), ("closed", False)]):
        (res / f"{i}.json").write_text(json.dumps(result(label, f"2026-12-07T1{i}:00:00Z", answered)), encoding="utf-8")
    data = bp.build([res], servers_file(tmp_path, ["open", "closed"]))
    by = {s["label"]: {f["name_en"]: f for f in s["figures"]} for s in data["servers"]}

    assert by["open"]["Cloudflare"]["median"] == 80.0 and "no_answer" not in by["open"]["Cloudflare"]
    closed = by["closed"]["Cloudflare"]
    assert closed["no_answer"] is True and closed["median"] is None and closed["bad_end"] is None
    assert closed["group"] == "latency_outside" and closed["runs"] == 2
    assert by["closed"]["TCI (DNS)"]["median"] == 1.1  # the places it did reach are unchanged
    assert "latency_outside" in next(s for s in data["servers"] if s["label"] == "closed")["groups"]


def test_services_come_in_the_page_order_and_each_figure_keeps_its_direction(tmp_path: Path) -> None:
    res = tmp_path / "results"
    res.mkdir()
    sites = [{"name": "Docker Hub", "status": "refused", "ms": None, "shared_address": False},
             {"name": "GitHub", "status": "ok", "ms": 340.0, "shared_address": True},
             {"name": "Not on the page", "status": "ok", "ms": 1.0, "shared_address": False}]
    r = {"schema": 1, "label": "a", "started": "2026-12-14T00:00:00Z",
         "disk": {"mixed_70_30_4k": {"iops": 1200.0, "latency_ms_p99": 79.0}}, "network": {"sites": sites}}
    (res / "0.json").write_text(json.dumps(r), encoding="utf-8")
    server = bp.build([res], servers_file(tmp_path, ["a"]))["servers"][0]

    assert [x["name_en"] for x in server["sites"]] == ["GitHub", "Docker Hub"]  # SITES' order; unknown ones left out
    github, docker = server["sites"]
    assert (github["usual"], github["through_proxy"], github["median"]) == ("ok", True, 340.0)
    assert (docker["usual"], docker["ok_percent"], docker["median"]) == ("refused", 0.0, None)
    assert "sites" in server["groups"] and "disk" in server["groups"]
    by = {f["name_en"]: f for f in server["figures"]}
    assert by["Database-like mix (4k)"]["more_is_better"] is True
    assert by["Database-like mix, slowest 1%"]["more_is_better"] is False


def test_a_finished_test_says_so_and_carries_who_paid_and_its_report(tmp_path: Path) -> None:
    res = tmp_path / "results"
    res.mkdir()
    for i, label in enumerate(["over", "over", "going"]):
        (res / f"{i}.json").write_text(json.dumps(result(label, f"2026-12-1{i}T00:00:00Z", True)), encoding="utf-8")
    p = servers_file(tmp_path, ["over", "going"])
    listed = json.loads(p.read_text(encoding="utf-8"))
    listed["servers"][0].update(finished=True, paid_by="pendar", in_use=True, report="some-report")
    listed["servers"][1].update(paid_by="provider")
    p.write_text(json.dumps(listed), encoding="utf-8")
    over, going = bp.build([res], p)["servers"]

    assert (over["finished"], over["paid_by"], over["in_use"], over["report"]) == (True, "pendar", True, "some-report")
    assert (over["first"], over["last"]) == ("2026-12-10T00:00:00Z", "2026-12-11T00:00:00Z")  # its own last run
    assert (going["finished"], going["paid_by"], going["in_use"]) == (False, "provider", False)
    assert "report" not in going


def test_an_unknown_payer_stops_the_build(tmp_path: Path) -> None:
    res = tmp_path / "results"
    res.mkdir()
    (res / "0.json").write_text(json.dumps(result("a", "2026-12-10T00:00:00Z", True)), encoding="utf-8")
    p = servers_file(tmp_path, ["a"])
    listed = json.loads(p.read_text(encoding="utf-8"))
    listed["servers"][0]["paid_by"] = "someone"
    p.write_text(json.dumps(listed), encoding="utf-8")
    try:
        bp.build([res], p)
    except ValueError as exc:
        assert "paid_by" in str(exc)
    else:
        raise AssertionError("a payer the page has no words for was accepted")


def test_the_real_list_names_a_payer_for_every_server() -> None:
    servers = json.loads(bp.SERVERS.read_text(encoding="utf-8"))["servers"]
    assert all(s.get("paid_by") in bp.PAID_BY for s in servers), [s["label"] for s in servers if not s.get("paid_by")]
    # a finished test names its report only by a plain slug: it goes into an address on the page
    assert all(s["report"].replace("-", "").isalnum() for s in servers if s.get("report"))
