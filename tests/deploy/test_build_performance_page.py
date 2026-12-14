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
