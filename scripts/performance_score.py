"""The performance page's score: one number out of 100 for each test server, and its place in the list.

The rules are public, in docs/performance-policy.md ("How the score is worked out"); change them there too, dated.

- A figure scores against the best server on the page: the best gets 100, and each halving of speed (or doubling of
  time) takes 20 points. The typical value counts for 70% and the bad end of the week for 30%.
- A group's score is the average of its figures, and the total is the weighted average of the groups (WEIGHTS).
- A group a server has no figures for is left out and the rest share its weight; `coverage` says how much was measured.
- The total is a whole number, and equal totals share a place: a smaller difference says nothing about the servers.
- Only a server with a full week of tests gets a place, and a container platform never does.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta

#: group -> its share of the total; they add up to 100
WEIGHTS = {"cpu": 20, "disk": 25, "steal": 5, "memory": 5, "crypto": 5, "latency_iran": 10, "latency_outside": 5,
           "dns": 5, "sites": 10, "download": 5, "upload": 5}
TYPICAL, BAD_END = 0.7, 0.3
POINTS_PER_HALVING = 20
#: percentage points of CPU taken by the host -> points lost (best is zero, which has no ratio to compare by)
POINTS_PER_STEAL_PERCENT = 10
#: times under this count as equal: nobody notices the difference between 0.6 and 0.9 ms
FLOOR_MS = 1.0
WEEK = timedelta(days=7)
#: speed that grows with the number of cores is compared per core, as the servers aren't the same size
PER_CORE = {"CPU, all cores"}


def _value(server: dict, figure: dict, end: str) -> float | None:
    v = figure[end]
    if v is None:
        return None
    if figure["unit_en"] == "ms":
        return max(v, FLOOR_MS)
    return v / server["cpus"] if figure["name_en"] in PER_CORE else v


def _points(value: float, best: float, more_is_better: bool) -> float:
    ratio = value / best if more_is_better else best / value
    return max(0.0, 100 + POINTS_PER_HALVING * math.log2(ratio)) if ratio > 0 else 0.0


def _groups(server: dict, best: dict[tuple[str, str, str], float]) -> dict[str, float]:
    points: dict[str, list[float]] = {}
    for f in server["figures"]:
        total = 0.0
        for end, share in (("median", TYPICAL), ("bad_end", BAD_END)):
            v = _value(server, f, end)
            if v is None:
                break
            if f["group"] == "steal":
                total += share * max(0.0, 100 - POINTS_PER_STEAL_PERCENT * v)
            else:
                b = best[f["group"], f["name_en"], end]
                total += share * (_points(v, b, f["more_is_better"]) if b > 0 else 0.0)
        else:
            points.setdefault(f["group"], []).append(total)
    if server["sites"]:
        points["sites"] = [s["ok_percent"] for s in server["sites"]]
    return {g: sum(p) / len(p) for g, p in points.items() if g in WEIGHTS}


def add_scores(servers: list[dict], now: datetime, containers: set[str]) -> None:
    """Give every server a `score`. `containers` are the labels of apps on container platforms."""
    best: dict[tuple[str, str, str], float] = {}
    for s in servers:
        for f in s["figures"]:
            for end in ("median", "bad_end"):
                v = _value(s, f, end)
                if v is not None:
                    key = (f["group"], f["name_en"], end)
                    best[key] = v if key not in best else (max if f["more_is_better"] else min)(best[key], v)
    for s in servers:
        groups = _groups(s, best)
        coverage = sum(WEIGHTS[g] for g in groups)
        total = sum(WEIGHTS[g] * p for g, p in groups.items()) / coverage if coverage else None
        first = datetime.fromisoformat(s["first"])
        status = "container" if s["label"] in containers else "first_week" if now - first < WEEK else "ranked"
        s["score"] = {"total": None if total is None else math.floor(total + 0.5), "coverage": coverage, "status": status,
                      "rank": None, "groups": {g: round(groups[g], 1) for g in WEIGHTS if g in groups}}
    ranked = [s["score"] for s in servers if s["score"]["status"] == "ranked" and s["score"]["total"] is not None]
    for score in ranked:
        score["rank"] = 1 + sum(o["total"] > score["total"] for o in ranked)
