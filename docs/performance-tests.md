# Server performance tests

> **Internal: how Pendar runs the tests.** The public rules are in [performance-policy.md](performance-policy.md),
> published since 2 Dec 2026. No provider has been tested yet.

The price page says what a server costs. These tests say what you get for it: how fast its CPU, disk and network
are, and how steady they stay over a week. Two plans at the same price can differ several times over in disk speed,
and an oversold host shows up only at busy hours.

## Who runs them

1. **Pendar, first.** Pendar rents the same size at each provider, as an ordinary customer, runs the tests for a
   week, publishes the results beside the prices, and deletes the server. One size to start: 2 vCPU, 4 GB of memory
   and 50 GB of disk, the size people open most on the price page.
2. **Anyone, later.** The same script runs on any Linux server. Results people send in are shown apart from Pendar's,
   and a result far from Pendar's for the same plan is checked before it's shown.

## The test

[`scripts/sarfeh-bench.sh`](../scripts/sarfeh-bench.sh) runs each test the same way on every server and writes one
JSON file per run. A full run takes about five minutes and writes a 1 GB file, deleted at the end.

| What | How | Why it matters |
|---|---|---|
| **CPU, one core and all cores** | `sysbench cpu`, 20 s each | One core: how fast a single request is served. All cores: how much work the server does at once. |
| **CPU taken by the host (steal)** | `/proc/stat`, at rest and during the tests | The clearest sign of an oversold host: the time your server waited while another customer used the CPU. |
| **Memory** | `sysbench memory`, 1 MB blocks | Rarely the bottleneck; a very low figure points at an old or crowded host. |
| **Disk, random 4k reads and writes** | `fio`, direct I/O, queue depth 32 | What a database does all day. |
| **Disk, sequential reads and writes** | `fio`, 1 MB blocks | Backups, logs, large files. |
| **Confirmed write, slowest 1%** | `fio`, 4k writes with `fsync`, one at a time | What a database waits for on every commit. A good average can hide very slow moments. |
| **Latency inside Iran** | `ping` to TCI, Shatel, Shecan, Electro, Aparat, Digikala and Snapp | How quickly users on the main Iranian networks reach the server. |
| **Latency outside Iran** | `ping` to Cloudflare and Google | How far the server is from the rest of the internet. |
| **Download speed** | 20 s from ArvanCloud's and IranServer's mirrors, and from Cloudflare | Each source is shown on its own: a provider's own mirror is naturally fast from its own servers. |

The disk test refuses a folder held in memory (`/tmp` on many systems), which would measure memory instead of disk.

## A week, not a run

One run says more about the neighbours that hour than about the provider. Each server is tested **every three
hours for seven days**, so busy evenings and quiet nights are both in, with a light network and steal check every
ten minutes in between:

```bash
# from a laptop that can log in to the rented server with sudo, at the repository root
scripts/setup_bench_server.sh SSH_HOST PROVIDER-2-4-50
```

That installs the script in `/opt/sarfeh-bench` with fio and sysbench, schedules both runs in
`/etc/cron.d/sarfeh-bench` (results in `/var/lib/sarfeh-bench/results`), and lets the site server read the results:
its key may only send that folder. A server that answers SSH only from inside Iran (HostIran's cloud server did, in
December 2026) is set up with `VIA=<a server in Iran that answers from anywhere>` before the command: the site server
then reaches it through that one, whose key for it may open a connection to the test servers and do nothing else.
Add the server to `deploy/sarfeh-site/performance-servers.json`, and the
performance page picks it up within the hour (`sarfeh-performance.timer`, [deploy/sarfeh-site/README.md](../deploy/sarfeh-site/README.md#performance)).

To read a week's results on your own machine:

```bash
python scripts/bench_summary.py results/ --json summary.json
```

[`scripts/bench_summary.py`](../scripts/bench_summary.py) gives each figure as the median of the week and its bad
end (the 10th percentile where more is better, the 90th where less is better), so a server that is fast but
unreliable shows both. A failed download counts as zero speed, and an unanswered ping as lost.

## What a result says, and what it doesn't

- It is **one server, in one week**. Another server of the same plan may sit on a quieter or a busier host. Each
  round is repeated, so the history shows how consistent a provider is.
- It is **the plan as sold**, at list price, with nothing tuned.
- It is **not a ranking of providers**. Support, uptime over months and the control panel matter too, and aren't
  measured here.

## Policy

The rules are public: [Performance test policy](performance-policy.md) (in Persian: [fa/performance-policy.md](fa/performance-policy.md)). Change them there, with the date.

## Cost

About 1–2 million Toman per provider per round for one size; providers that bill by the hour (Liara, ArvanCloud)
cost a week's worth. Starting with the hourly-billed providers keeps the first round cheap.
