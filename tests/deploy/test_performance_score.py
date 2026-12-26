"""scripts/performance_score.py: the performance page's score and ranking."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import performance_score as ps  # noqa: E402

NOW = datetime(2026, 12, 24, tzinfo=UTC)


def fig(group: str, median: float | None, bad: float | None, name: str = "x", unit: str = "MB/s", more: bool = True) -> dict:
    return {"group": group, "name_en": name, "unit_en": unit, "median": median, "bad_end": bad, "more_is_better": more}


def server(label: str, *figures: dict, first: str = "2026-12-01T00:00:00Z", cpus: int = 2, sites: tuple = ()) -> dict:
    return {"label": label, "cpus": cpus, "first": first, "figures": list(figures),
            "sites": [{"ok_percent": p} for p in sites]}


def scored(*servers: dict, containers: frozenset[str] = frozenset()) -> dict[str, dict]:
    ps.add_scores(list(servers), NOW, set(containers))
    return {s["label"]: s["score"] for s in servers}


def test_weights_add_up_to_100() -> None:
    assert sum(ps.WEIGHTS.values()) == 100


def test_the_best_gets_100_and_half_the_speed_or_twice_the_time_loses_20() -> None:
    s = scored(server("a", fig("disk", 100, 100), fig("dns", 10, 10, unit="ms", more=False)),
               server("b", fig("disk", 50, 50), fig("dns", 20, 20, unit="ms", more=False)))
    assert (s["a"]["total"], s["b"]["total"]) == (100, 80)
    assert s["b"]["groups"] == {"disk": 80.0, "dns": 80.0}
    assert (s["a"]["rank"], s["b"]["rank"]) == (1, 2)


def test_a_bad_end_counts_for_30_percent() -> None:
    s = scored(server("a", fig("disk", 100, 100)), server("b", fig("disk", 100, 50)))
    assert s["b"]["total"] == 94


def test_all_cores_speed_is_per_core_and_times_under_1_ms_are_equal() -> None:
    s = scored(server("big", fig("cpu", 800, 800, name="CPU, all cores"), fig("latency_iran", 0.5, 0.5, unit="ms", more=False), cpus=16),
               server("small", fig("cpu", 100, 100, name="CPU, all cores"), fig("latency_iran", 0.9, 0.9, unit="ms", more=False)))
    assert (s["big"]["total"], s["small"]["total"]) == (100, 100)
    assert (s["big"]["rank"], s["small"]["rank"]) == (1, 1)  # equal scores share a place


def test_steal_costs_10_points_a_percent_and_services_score_their_share() -> None:
    s = scored(server("a", fig("steal", 2, 2, unit="%", more=False), sites=(100, 50)))
    assert s["a"]["groups"] == {"steal": 80.0, "sites": 75.0}


def test_what_was_not_measured_is_left_out_not_scored_zero() -> None:
    s = scored(server("a", fig("disk", 100, 100), fig("latency_outside", None, None, unit="ms", more=False)), server("empty"))
    assert (s["a"]["total"], s["a"]["coverage"]) == (100, 25)
    assert (s["empty"]["total"], s["empty"]["rank"]) == (None, None)


@pytest.mark.parametrize("first, status, rank", [("2026-12-17T00:00:00Z", "ranked", 1), ("2026-12-17T00:00:01Z", "first_week", None)])
def test_a_place_needs_a_full_week(first: str, status: str, rank: int | None) -> None:
    s = scored(server("new", fig("disk", 200, 200), first=first), server("old", fig("disk", 100, 100)))
    assert (s["new"]["status"], s["new"]["rank"]) == (status, rank)
    assert s["old"]["rank"] == (2 if rank else 1)


def test_a_container_platform_gets_a_score_but_no_place() -> None:
    s = scored(server("app", fig("disk", 100, 100)), server("vm", fig("disk", 50, 50)), containers=frozenset({"app"}))
    assert (s["app"]["total"], s["app"]["status"], s["app"]["rank"]) == (100, "container", None)
    assert s["vm"]["rank"] == 1
