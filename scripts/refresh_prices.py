"""Refresh the public price table from the providers' own pages, without the app or its database.

    python scripts/refresh_prices.py --state var/prices-state.json --out site/public/prices.json
    python scripts/refresh_prices.py ... --approve iranserver     # apply a move the guardrails held for review
    python scripts/refresh_prices.py ... --only liara --only chabokan
    python scripts/refresh_prices.py ... --import data/price-files/arvancloud-2026-11-24.json
    python scripts/refresh_prices.py ... --saved hostiran=cloud-info.json   # a provider's page saved from a browser

Each provider's page is read with the same adapter and the same guardrails as an installation's price sync
(packages/provider_adapters/sync.py). What happens to a provider:

* read and understood: its rows are replaced by what the page says now, with today as their read date;
* the page couldn't be read or understood: its last good rows stay, with the date they were read;
* prices moved more than the guardrail allows: nothing is applied until it is approved with --approve.

The last good rows are kept in the state file, so a failed read never brings back older prices. Providers never
read live (ArvanCloud, whose site blocks automated reading; Abrha) keep their catalog rows, until a reviewed price
file is applied with --import: someone copies the prices from the official page into a file
(docs/provider-adapters.md), and it goes through the same guardrails as a read. The report printed at the end lists
every change, so it can be checked before it is published.

What a read changes is also kept as an event (scripts/price_feed.py): published as changes.json beside the table,
and posted to Telegram and Bale when notify.json beside the state file names a bot and a channel.

Each live read is also counted in read-health.json beside the state (scripts/read_health.py): a provider that reads
fine and then fails several runs in a row, a read held for review, or one that removes most of a provider's rows is
logged as `{"alert": "price_read", ...}` and sent to the owner when admin-notify.json is set up.

When publish.json beside the state file names a signing key and Sarfeh's price service, each run (an --offline one
too) also signs the whole catalog and sends it there, which is where installations update their prices from
(apps/relay/finops_relay/prices.py):

    {"key_file": "catalog-signing-key", "hubs": ["https://sarfeh-api-ir.pendarsolutions.ir", "https://..."]}

It is sent every run, even when no price moved: the service keeps a catalog only if it is newer, the read dates in it
show installations that the prices were checked again, and a mirror that was down catches up on the next run.

Plans a provider submitted itself (apps/submit, docs/provider-submissions.md) are put in the same state by
apply_submission, when the owner approves them; a provider that isn't in the seed comes with its name, policy and VAT
rule (`submitted_providers`), merged into the catalog here. No adapter reads them, so a run leaves them as they are.
Both writers take state_lock() first.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import copy
import json
import sys
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT / "scripts"))

import price_feed  # noqa: E402
import read_health  # noqa: E402
import static_pages  # noqa: E402

from pricing_engine import load_seed_snapshot  # noqa: E402
from pricing_engine.catalog import CatalogSnapshot  # noqa: E402
from pricing_engine.models import BillingRule, CatalogItem, Provider  # noqa: E402
from pricing_engine.size_table import size_table  # noqa: E402
from provider_adapters import (  # noqa: E402
    ADAPTERS,
    ManualPriceAdapter,
    ParseError,
    RawCatalog,
    build_feed,
    natural_key,
    plan_sync,
    sign_feed,
)

STATE_SCHEMA = 1
#: a price read longer ago than this is marked on the page, so nobody mistakes it for today's
OLD_AFTER_DAYS = 14


def _dump(item: CatalogItem) -> dict[str, Any]:
    """A row as stored: its own fields only (computed ones such as price_rial are worked out again on load)."""
    return item.model_dump(mode="json", include=set(CatalogItem.model_fields))


@contextlib.contextmanager
def state_lock(state_path: Path) -> Iterator[None]:
    """Hold the state's lock (prices.lock beside it): the timer's run and an approved submission both read, change and
    write the state, and neither may write over the other's change. Where there's no fcntl (Windows) it's a no-op:
    the server is Linux, and a laptop runs one at a time."""
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with open(state_path.with_name("prices.lock"), "a", encoding="utf-8") as f:
        try:
            import fcntl
        except ImportError:
            yield
            return
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def save_state(state: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema": STATE_SCHEMA, "providers": {}}
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("schema") != STATE_SCHEMA:
        raise SystemExit(f"{path}: unknown state schema {state.get('schema')}")
    return state


def _fetch(adapter: Any, timeout_s: float) -> tuple[Any, Exception | None]:
    async def run() -> Any:
        return await asyncio.wait_for(adapter.fetch_catalog(), timeout_s)

    try:
        return asyncio.run(run()), None
    except Exception as exc:  # noqa: BLE001 - any failure leaves the last good rows in place
        return None, exc


def refresh(state: dict[str, Any], *, only: set[str], approve: set[str], timeout_s: float,
            saved: dict[str, Path] | None = None) -> list[dict[str, Any]]:
    """Read each provider and update `state` in place. Returns one report entry per provider read.

    `saved`: a provider's source as saved from a browser, read by its own adapter instead of fetching it (for a source
    behind a browser check). Then only those providers are read."""
    saved = saved or {}
    only = set(saved) or only
    seed = load_seed_snapshot()
    reports = []
    for pid, cls in ADAPTERS.items():
        if only and pid not in only:
            continue
        adapter = cls()
        kept = state["providers"].get(pid)
        previous = ([CatalogItem.model_validate(i) for i in kept["items"]] if kept
                    else [i for i in seed.items if i.provider_id == pid])
        if pid in saved:
            # read when the copy was saved, not when it is applied: a copy from last week isn't today's read
            taken = datetime.fromtimestamp(saved[pid].stat().st_mtime, UTC)
            raw, error = RawCatalog(pid, adapter.source_url, taken, saved[pid].read_text(encoding="utf-8")), None
        else:
            raw, error = _fetch(adapter, timeout_s)
        plan = plan_sync(adapter, raw, previous, parse_error=error)
        entry = {"provider_id": pid, "status": plan.status, "error": plan.error, "warnings": plan.warnings,
                 "changes": plan.summary()["changes"], "applied": False,
                 "rows_before": sum(1 for p in previous if (p.service_type, p.product_family) in adapter.scope)}
        if plan.applicable or (plan.status == "quarantined" and pid in approve):
            fresh = adapter.normalize_catalog(raw)
            ids = {natural_key(p): p.id for p in previous}
            for item in fresh:
                item.id = ids.get(natural_key(item), item.id)  # the same row keeps its identity
            outside = [p for p in previous if (p.service_type, p.product_family) not in adapter.scope]
            since = kept["read_on"][:10] if kept else seed.snapshot_at.date().isoformat()
            entry["event"] = price_feed.event(pid, previous, outside + fresh, raw.fetched_at, since=since,
                                              **({"source": "file"} if pid in saved else {}))
            state["providers"][pid] = {
                "read_on": raw.fetched_at.isoformat(timespec="seconds"),
                "source_url": raw.source_url,
                "items": [_dump(i) for i in outside + fresh],
            }
            # the provider's own source again: terms it once submitted no longer describe these rows
            state.get("submitted_providers", {}).pop(pid, None)
            entry["applied"] = True
        reports.append(entry)
    state["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    return reports


def import_file(state: dict[str, Any], path: Path, *, approve: set[str]) -> dict[str, Any]:
    """Apply a reviewed price file to `state`: the rows it names get its prices and today as their read date, the
    provider's other rows stay as they were. Returns a report entry like refresh()'s."""
    content = path.read_text(encoding="utf-8")
    try:
        pid = json.loads(content).get("provider_id")
    except (json.JSONDecodeError, AttributeError) as exc:
        raise SystemExit(f"{path}: not a price file ({exc})") from exc
    kept = state["providers"].get(pid)
    seed = load_seed_snapshot()
    previous = ([CatalogItem.model_validate(i) for i in kept["items"]] if kept
                else [i for i in seed.items if i.provider_id == pid])
    if not previous:
        raise SystemExit(f"{path}: the catalog has no provider {pid!r}")
    adapter = ManualPriceAdapter(pid, previous)
    raw, error = None, None
    try:
        raw = adapter.load(content)
    except ParseError as exc:
        error = exc
    plan = plan_sync(adapter, raw, previous, parse_error=error)
    entry = {"provider_id": pid, "status": plan.status, "error": plan.error, "warnings": plan.warnings,
             "changes": plan.summary()["changes"], "applied": False}
    if raw is not None and (plan.applicable or (plan.status == "quarantined" and pid in approve)):
        fresh = {natural_key(i): i for i in adapter.normalize_catalog(raw)}
        merged = [fresh.get(natural_key(p), p) for p in previous]
        since = kept["read_on"][:10] if kept else seed.snapshot_at.date().isoformat()
        entry["event"] = price_feed.event(pid, previous, merged, raw.fetched_at, since=since, source="file")
        state["providers"][pid] = {
            "read_on": raw.fetched_at.isoformat(timespec="seconds"),
            "source_url": raw.source_url,
            "from_file": path.name,
            "items": [_dump(i) for i in merged],
        }
        entry["applied"] = True
    state["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    return entry


def snapshot_from(state: dict[str, Any], at: datetime) -> CatalogSnapshot:
    """The catalog with every provider read live replaced by its last good rows, and the providers that submitted
    their prices merged in: a new one with its name, policy and VAT rule; one already in the seed with its policy
    updated by the terms it submitted."""
    seed = load_seed_snapshot(snapshot_at=at)
    providers, policy, rules = dict(seed.providers), copy.deepcopy(seed.policy), dict(seed.billing_rules)
    for pid, sub in state.get("submitted_providers", {}).items():
        if pid not in providers and sub.get("provider"):
            providers[pid] = Provider.model_validate(sub["provider"])
        policy["providers"][pid] = {**policy["providers"].get(pid, {}), **sub["policy"]}
        for r in sub.get("billing_rules", []):
            rules[r["rule_id"]] = BillingRule.model_validate(r)
    live = {pid: [CatalogItem.model_validate(i) for i in p["items"]] for pid, p in state["providers"].items()}
    items = [i for i in seed.items if i.provider_id not in live] + [i for rows in live.values() for i in rows]
    return CatalogSnapshot(providers=providers, items=items, billing_rules=rules, policy=policy,
                           equivalence_rules=seed.equivalence_rules, recommendation_rules=seed.recommendation_rules,
                           snapshot_at=at)


def apply_submission(state: dict[str, Any], provider_id: str, items: list[CatalogItem], *, at: datetime,
                     read_on: datetime, source_url: str, provider: dict[str, Any] | None, policy: dict[str, Any],
                     billing_rules: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Put a provider's approved submission in `state`: its plans replace the provider's rows, dated `read_on` (when
    the provider sent them), and its terms go in `submitted_providers`. Returns the change as an event (at `at`, when
    it is approved) for a provider already on the page; a new one gets its "joined" event from joined()."""
    seed = load_seed_snapshot()
    kept = state["providers"].get(provider_id)
    previous = ([CatalogItem.model_validate(i) for i in kept["items"]] if kept
                else [i for i in seed.items if i.provider_id == provider_id])
    event = None
    if previous:
        since = kept["read_on"][:10] if kept else seed.snapshot_at.date().isoformat()
        event = price_feed.event(provider_id, previous, items, at, since=since, source="provider")
    state["providers"][provider_id] = {
        "read_on": read_on.isoformat(timespec="seconds"),
        "source_url": source_url,
        "source": "submission",
        "items": [_dump(i) for i in items],
    }
    state.setdefault("submitted_providers", {})[provider_id] = {
        "provider": None if provider_id in seed.providers else provider,
        "policy": policy,
        "billing_rules": billing_rules,
    }
    state["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    return event


def provider_names(snap: CatalogSnapshot) -> dict[str, dict[str, str]]:
    return {pid: {"name_fa": p.name_fa or p.name_en, "name_en": p.name_en} for pid, p in snap.providers.items()}


def write_outputs(state: dict[str, Any], feed: dict[str, Any], out: Path, now: datetime) -> int:
    """Write the page's price table (out) and its record of changes (changes.json beside it), each whole or not at
    all, then the plain pages made from the table (scripts/static_pages.py) when the built site is beside it.
    Returns the table's size in bytes."""
    text = render(state, now)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(out)  # a reader never sees half a file
    changes = out.with_name("changes.json")
    tmp = changes.with_suffix(".tmp")
    tmp.write_text(price_feed.published(feed, provider_names(snapshot_from(state, now))), encoding="utf-8",
                   newline="\n")
    tmp.replace(changes)
    try:
        static_pages.write(out.parent)
    except Exception as exc:  # a copy of the table for search engines: never a reason for a refresh to fail
        print(f"static pages not written: {exc!r}", file=sys.stderr)
    return len(text.encode())


def publish_if_set_up(state: dict[str, Any], state_path: Path, now: datetime) -> list[str]:
    """Send the catalog to the price service when publish.json beside the state file says where."""
    publish = state_path.with_name("publish.json")
    if not publish.exists():
        return []
    return publish_catalog(state, now, json.loads(publish.read_text(encoding="utf-8")), state_path.parent)


def joined(feed: dict[str, Any], state: dict[str, Any], at: datetime) -> list[dict[str, Any]]:
    """Providers on the page for the first time, each as an event of its own with every plan. The first run that
    keeps this record takes everyone already there as known."""
    snap = snapshot_from(state, at)
    present = sorted({i.provider_id for i in snap.items} & set(snap.policy["providers"]))
    seen = feed.get("providers_seen")
    feed["providers_seen"] = sorted(set(seen or []) | set(present))
    if seen is None:
        return []
    return [price_feed.added(pid, snap.provider_items(pid), at) for pid in present if pid not in seen]


def render(state: dict[str, Any], at: datetime) -> str:
    table = size_table(snapshot_from(state, at))
    for size in table["sizes"]:
        for offer in size["offers"]:
            read = offer.get("read_on")
            if read and (at.date() - date.fromisoformat(read[:10])).days > OLD_AFTER_DAYS:
                offer["old_after_days"] = OLD_AFTER_DAYS
    # when each provider was last read live: the page shows this beside the per-row dates
    table["live_read"] = {pid: p["read_on"] for pid, p in sorted(state["providers"].items())}
    return json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n"


def _put(url: str, content: bytes, signature: str) -> str:
    import httpx

    r = httpx.put(url, content=content, timeout=60, headers={
        "X-Catalog-Signature": signature, "Content-Type": "application/json", "User-Agent": "sarfeh-price-reader"})
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    return r.json().get("status", "?")


def publish_catalog(state: dict[str, Any], at: datetime, config: dict[str, Any], state_dir: Path,
                    send: Any = None) -> list[str]:
    """Sign the whole catalog (each provider's last good rows; the seed's rows for providers never read live), keep a
    copy beside the state file, and send it to each of the price service's mirrors. Returns a line per mirror."""
    key = (state_dir / config["key_file"]).read_text(encoding="utf-8").strip()
    read_on = {pid: p["read_on"] for pid, p in state["providers"].items()}
    content = build_feed(snapshot_from(state, at).items, at, read_on)
    signature = sign_feed(content, key)
    out = state_dir / "catalog"
    out.mkdir(exist_ok=True)
    for name, data in (("catalog.json", content), ("catalog.json.sig", signature.encode())):
        tmp = out / f"{name}.tmp"
        tmp.write_bytes(data)
        tmp.replace(out / name)
    lines = []
    for hub in config.get("hubs", []):
        try:
            lines.append(f"{hub}: {(send or _put)(hub.rstrip('/') + '/v1/prices', content, signature)}")
        except Exception as exc:  # noqa: BLE001 - one mirror down must not stop the others or the table
            lines.append(f"{hub}: failed ({type(exc).__name__}: {str(exc)[:200]})")
    return lines


def check_reads(reports: list[dict[str, Any]], state_path: Path, state: dict[str, Any], post: Any = None) -> int:
    """Count this run's live reads in read-health.json and raise the alerts they call for. Returns how many were sent
    to the owner. Never a reason for the refresh to fail."""
    try:
        path = read_health.path_for(state_path)
        health = read_health.load(path)
        now = datetime.now(UTC)
        names = {pid: n["name_fa"] for pid, n in provider_names(snapshot_from(state, now)).items()}
        alerts = read_health.update(health, reports, now, names)
        read_health.save(path, health)
        return read_health.send(alerts, state_path.parent, post)
    except Exception as exc:  # noqa: BLE001
        print(f"read health not updated: {exc!r}", file=sys.stderr)
        return 0


def _print_report(reports: list[dict[str, Any]]) -> None:
    for r in reports:
        mark = "applied" if r["applied"] else "kept last good rows"
        print(f"{r['provider_id']:<11} {r['status']:<11} {mark}")
        if r["error"]:
            print(f"    error: {r['error'][:200]}")
        for w in r["warnings"]:
            print(f"    warning: {w}")
        for c in r["changes"]:
            print(f"    {c['kind']:<8} {c['sku']}: {c['old_price_toman']} -> {c['new_price_toman']}  {','.join(c['fields'])}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--state", type=Path, default=ROOT / "var" / "prices-state.json")
    ap.add_argument("--out", type=Path, default=ROOT / "site" / "public" / "prices.json")
    ap.add_argument("--only", action="append", default=[], help="read only this provider (repeatable)")
    ap.add_argument("--approve", action="append", default=[], help="apply a held move for this provider")
    ap.add_argument("--offline", action="store_true", help="read nothing; rebuild the table from the state file")
    ap.add_argument("--saved", action="append", default=[], metavar="PROVIDER=FILE",
                    help="read a provider's source from a copy saved in a browser, with its own adapter (repeatable)")
    ap.add_argument("--import", dest="price_file", type=Path, metavar="FILE",
                    help="apply a reviewed price file and read nothing else (for a provider that can't be read)")
    ap.add_argument("--timeout", type=float, default=60.0)
    args = ap.parse_args()

    with state_lock(args.state):
        return _run(args)


def _run(args: argparse.Namespace) -> int:
    state = _load_state(args.state)
    feed_path = args.state.with_name("price-changes.json")
    feed = price_feed.load(feed_path)
    known = feed.get("providers_seen")
    new_providers = joined(feed, state, datetime.now(UTC))
    price_feed.add(feed, new_providers)
    for e in new_providers:
        print(f"{e['provider_id']:<11} joined the page with {len(e['new'])} plans")
    if new_providers or known is None:
        price_feed.save(feed_path, feed)
    if not args.offline:
        if args.price_file:
            reports = [import_file(state, args.price_file, approve=set(args.approve))]
        else:
            saved = {}
            for spec in args.saved:
                pid, _, path = spec.partition("=")
                if pid not in ADAPTERS or not path:
                    raise SystemExit(f"--saved {spec}: expected PROVIDER=FILE, with one of {', '.join(ADAPTERS)}")
                saved[pid] = Path(path)
            reports = refresh(state, only=set(args.only), approve=set(args.approve), timeout_s=args.timeout,
                              saved=saved)
        _print_report(reports)
        save_state(state, args.state)
        if not args.price_file and not args.saved:  # a copy or a file says nothing about reading the page
            check_reads(reports, args.state, state)
        price_feed.add(feed, [r["event"] for r in reports if r.get("event")])
        notify = args.state.with_name("notify.json")
        if notify.exists():
            names = {pid: n["name_fa"] for pid, n in provider_names(snapshot_from(state, datetime.now(UTC))).items()}
            posted = price_feed.post_pending(feed, json.loads(notify.read_text(encoding="utf-8")), names)
            if posted:
                print(f"posted {posted} price change(s)")
        price_feed.save(feed_path, feed)
    now = datetime.now(UTC)
    size = write_outputs(state, feed, args.out, now)
    print(f"wrote {args.out} ({size // 1024} KB)")
    for line in publish_if_set_up(state, args.state, now):
        print(f"published to {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
