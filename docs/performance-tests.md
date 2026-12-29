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
JSON file per run. A full run takes about five minutes, writes a 1 GB file (deleted at the end), downloads about
130 MB and uploads 25 MB: about 1 GB a day in all at eight runs a day, which matters on a plan that charges for
traffic.

| What | How | Why it matters |
|---|---|---|
| **CPU, one core and all cores** | `sysbench cpu`, 20 s each | One core: how fast a single request is served. All cores: how much work the server does at once. |
| **CPU, slowest second** | the all-cores run, second by second: the slowest against the median (the first second, which starts the threads, left out) | A speed that drops in the middle of the work, which the run's average hides. |
| **Encryption** | `openssl speed`, one core, 3 s each: AES-256-GCM in 16 KB blocks, ECDSA P-256 signatures | What every HTTPS site does. Old CPUs, or a host that hides the CPU's AES instructions, are several times slower. The server's own OpenSSL is used and its version recorded: versions differ a little in speed. |
| **CPU taken by the host (steal)** | `/proc/stat`, at rest and during the tests | The clearest sign of an oversold host: the time your server waited while another customer used the CPU. |
| **Memory** | `sysbench memory`, 1 MB blocks | Rarely the bottleneck; a very low figure points at an old or crowded host. |
| **Disk, random 4k reads and writes** | `fio`, direct I/O, queue depth 32 | What a database does all day. |
| **Disk, sequential reads and writes** | `fio`, 1 MB blocks | Backups, logs, large files. |
| **Confirmed write, slowest 1%** | `fio`, 4k writes with `fsync`, one at a time | What a database waits for on every commit. A good average can hide very slow moments. |
| **Disk, database-like mix** | `fio`, 4k, 70% random reads and 30% random writes at once, queue depth 16: operations a second and the slowest 1% | Closer to a busy database than reads or writes alone. |
| **Latency inside Iran** | `ping` to TCI, Shatel, Shecan, Electro, Aparat, Digikala and Snapp | How quickly users on the main Iranian networks reach the server. |
| **Latency outside Iran** | `ping` to Cloudflare and Google | How far the server is from the rest of the internet. |
| **DNS** | three questions each, straight to the resolver the server was given (past a local cache such as systemd-resolved): `www.google.com`, and a made-up name under google.com it can't have seen | The time every connection to a new name waits first. The resolver's address is recorded: it is the provider's unless someone changed it. |
| **Developer services** | one small request each (a few KB) to GitHub, GitHub's raw files and images (ghcr.io), Docker Hub, PyPI, npm, Go modules, Google, the Ubuntu archive, Let's Encrypt and Hugging Face | Whether installs work from the server. Each check is *ok*, *refused* (the service answered 403 or 451, as with sanctions), *filtered* (Iran's filter page, 10.10.34.0/24), *no answer*, or *error*. When four or more different services resolve to one address, the server's DNS is sending them to a proxy, and the result says so: HostIran's DNS did, in December 2026. |
| **Download speed** | 20 s from ArvanCloud's and IranServer's mirrors, and from Cloudflare | Each source is shown on its own: a provider's own mirror is naturally fast from its own servers. |
| **Upload speed** | 25 MB to Cloudflare, stopped at 20 s | Backups and serving users send data out. Only outside Iran for now: no source inside Iran takes uploads. |

The disk test refuses a folder held in memory (`/tmp` on many systems), which would measure memory instead of disk.

## A week, not a run

One run says more about the neighbours that hour than about the provider. Each server is tested **every three
hours for seven days**, so busy evenings and quiet nights are both in, with a light check every ten minutes in
between (steal, latency, DNS and developer services: no load, a few KB):

```bash
# from a laptop that can log in to the rented server with sudo, at the repository root
scripts/setup_bench_server.sh SSH_HOST PROVIDER-2-4-50
```

That installs the script in `/opt/sarfeh-bench` with fio and sysbench, schedules both runs in
`/etc/cron.d/sarfeh-bench` (results in `/var/lib/sarfeh-bench/results`), and lets the site server read the results:
its key may only send that folder. A server that answers SSH only from inside Iran (HostIran's cloud server did, in
December 2026) is set up with `VIA=<a server in Iran that answers from anywhere>` before the command: the site server
then reaches it through that one, whose key for it may open a connection to the test servers and do nothing else.
A server the site server reaches directly (Mahan Cloud's and TrustHost's did, in December 2026) needs no `VIA`.
A server whose SSH lets in only listed users (Mahan Cloud's image allows only `root`) gets the results user added in
`/etc/ssh/sshd_config.d/60-sarfeh-results.conf`; the users already allowed stay allowed.
Add the server to `deploy/sarfeh-site/performance-servers.json`, and the
performance page picks it up within the hour (`sarfeh-performance.timer`, [deploy/sarfeh-site/README.md](../deploy/sarfeh-site/README.md#performance)).

### When a test ends

1. Stop the schedule on the test server while it still exists: move `/etc/cron.d/sarfeh-bench` away (on a container
   platform, stop the app).
2. Let the site server read the results one last time (`sudo systemctl start sarfeh-performance`, or wait for the
   hour), and check that the last result in `~/sarfeh/state/bench/<host>` is the server's last one.
3. Set `"finished": true` on its entry in `performance-servers.json`, and `"report"` to its report's name once that
   is published (the list of reports is `site/src/report-list.ts`). Push, and `git pull` in `~/sarfeh/src`.

From then on the server isn't read again: the results kept on the site server are its figures for good, the page
lists it under finished tests with its last run as the end of the test, and its dates no longer move. Those kept
results are the only copy the page is built from, so they stay in `~/sarfeh/state/bench/`.

### On a container platform

A provider that sells containers, not servers (PaastaCloud), is tested as an app:
[`deploy/paas-bench`](../deploy/paas-bench/) is an image with the same script, fio and sysbench, whose `run.sh` keeps
the same schedule in a loop (the light run every ten minutes, every test every third hour) and serves the results
at the app's `/results.tgz` over HTTPS. Results and the disk test are on the app's persistent disk at `/data`: the
disk a customer buys there (the container's own filesystem is an overlay, which the test refuses).

```bash
# after installing the provider's CLI and logging in (paasta login), at the repository root
deploy/paas-bench/deploy.sh                 # PLAN, REGION, BILLING and NAME can be set; see the script
```

Its entry in `performance-servers.json` has `fetch_url` (the app's address + `/results.tgz`) instead of
`fetch_from`; `fetch_via` names an SSH host that fetches it where the site server can't reach the address.
Inside a container `nproc` counts the host's cores, so the script reads the plan's CPU limit (cgroup `cpu.max`) for
the all-cores test and records it, and the memory limit, as the server's size. What a container can't show the
same way: CPU steal comes from `/proc/stat`, which is the host's, and pings may be refused without the raw-socket
permission; both are reported as measured, not hidden.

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
