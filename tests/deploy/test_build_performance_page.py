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
