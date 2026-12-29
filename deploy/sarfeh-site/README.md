# The public website at pendarsolutions.ir/sarfeh/

The website in `site/` (the price page and the tool's landing page), built for the `/sarfeh/` folder of
pendarsolutions.ir and served from Pendar's company server.

```text
visitor ─ Cloudflare ─ mn2-nginx (edge.conf: /sarfeh/) ─ sarfeh-site:80 (nginx, ~/sarfeh/www)
                                                          ▲
                        sarfeh-prices.timer, twice a day ─┘ rewrites ~/sarfeh/www/prices.json, and the plain pages
                                                            made from it (prices/<size>/, prices/<provider>/, sitemap.xml)
                 sarfeh-stats.timer, every ten minutes ─── counts visits from ~/sarfeh/logs, writes ~/sarfeh/stats
     sarfeh-stats-live.service, every 20 seconds ─── who opened a page lately, writes ~/sarfeh/stats/live.json
         sarfeh-performance.timer, every hour ─── reads the test servers' results, rewrites ~/sarfeh/www/performance.json
```

## On the server (`~/sarfeh`)

| Path | What |
| --- | --- |
| `src/` | A clone of this repository; the refresh runs `src/scripts/refresh_prices.py` |
| `venv/` | Python for the refresh (`pip install -r src/requirements.txt -c src/constraints.txt`) |
| `state/prices-state.json` | Each provider's last good rows, so a failed read never brings back older prices |
| `state/read-health.json` | Each provider's run of failed or held reads (`scripts/read_health.py`): a provider that read fine and fails three runs in a row, a held read, or one that drops most of a provider's rows is sent to the owner through `state/admin-notify.json`, and shown on the admin page |
| `www/` | The built site, and `prices.json` |
| `www/prices/<cpu>cpu-<ram>gb/`, `www/prices/<provider>/`, `www/sitemap.xml` | Plain HTML pages made from `prices.json` for search engines (`scripts/static_pages.py`), one per size and per provider, plus the price page's first comparison inside its root element; rewritten by every refresh and by `deploy.sh`. The domain's `robots.txt`, which names the sitemap, is Pendar's homepage's file: `~/pendar-site/html/robots.txt` |
| `compose.yml`, `site.conf`, `stats.py` | Copied from here by `deploy.sh` |
| `logs/access.log` | The site's requests since the last count; `stats.py` empties it every ten minutes |
| `state/stats.json` | Visit counts per day, and GitHub's numbers per day |
| `stats/` | The visit counts, served at `/sarfeh/admin/visits/` behind the admin password (beside the price submissions at `/sarfeh/admin/`), and their font, copied from `src/` by `deploy.sh` |
| `stats-auth/htpasswd`, `state/stats-password.txt` | The panel's password: as nginx checks it, and as the owner types it |
| `state/submissions.db`, `state/submissions/` | Providers' price submissions and their files (container `sarfeh-submit`, [docs/provider-submissions.md](../../docs/provider-submissions.md)); reviewed at `/sarfeh/admin/` (the "Price submissions" tab), with the same password |
| `state/admin-secret`, `state/admin-nginx.conf` | The header nginx adds to the owner's requests to that service; made once by `deploy.sh` |
| `state/bench/<host>/` | Each test server's results as last read (`sarfeh-performance.timer`), so one that can't be reached keeps its figures |
| `~/.ssh/sarfeh-bench-pull`, the `# sarfeh-bench` blocks in `~/.ssh/config` | The key that reads the test servers' results, and how each is reached (`scripts/setup_bench_server.sh`) |
| `state/smtp.json`, `state/admin-notify.json` | Optional: email to providers, and a Telegram message to the owner on a new request (not set up as of 2026-11-29) |

## Deploying a change to the site

```bash
deploy/sarfeh-site/deploy.sh        # build for /sarfeh/, copy it over, pull the repository, reload
```

## Visits: the owner's panel

https://pendarsolutions.ir/sarfeh/admin/visits/ (the "Visits" tab of the admin pages; the old /sarfeh/stats/ redirects there) shows how many people opened the site, where they came from, which shared
comparisons were opened, and GitHub's stars and installer downloads. The user name is `sarfeh`, and the password is
on the server:

```bash
ssh ubuntu@159.195.110.103 cat sarfeh/state/stats-password.txt
```

`sarfeh-stats.timer` runs `stats.py` every ten minutes. It takes the access log from nginx, adds it to the counts,
deletes it, and rewrites the pages. No cookie is set and nothing runs in a visitor's browser.

- **A visitor** is counted once a day: the address without its last part plus the browser, hashed with a key that is
  thrown away when the day ends. Only counts are kept, so nobody can be recognised, the next day included.
- **Left out:** crawlers and scripts, apps drawing a link preview (counted apart, as a sign the link was pasted
  somewhere), and whoever opens the panel, for the rest of that day.
- **Installs** are GitHub's download count for each release's `install.sh`. An installation reports nothing back, so
  there is no count of servers running it.
- **GitHub's own traffic** (who looked at the repository) needs a token that may read it. Put a fine-grained token
  with read access to the repository's Administration in `~/sarfeh/state/github-token` (mode 600) and the panel
  adds it; GitHub keeps only two weeks, and the panel keeps every day it has seen.

To set a new password, or the first one on a new server:

```bash
cd ~/sarfeh && umask 077 && openssl rand -base64 18 > state/stats-password.txt \
  && printf 'sarfeh:%s\n' "$(openssl passwd -apr1 -stdin < state/stats-password.txt)" > stats-auth/htpasswd \
  && chmod 644 stats-auth/htpasswd
```

To see what the last runs did, and to run one now:

```bash
journalctl -u sarfeh-stats -n 20
sudo systemctl start sarfeh-stats
```

Every page is written in Persian and English at once, and `lang.js` shows the one chosen on the site (Persian until then).

**Right now** (`/sarfeh/admin/visits/live.html`) shows who opened a page in the last 30 minutes, and how many in the
last 5: `sarfeh-stats-live.service` runs `stats.py --live --every 20`, which reads the log nginx is still writing
(without taking it) on top of the last 30 minutes the state keeps, and writes `stats/live.json`. It keeps nothing of
its own; the ten-minute run still does all the counting. Each visitor is a row with the pages they opened, where they
came from, country and device: no address, and not the day's hash. The pages run no script, so someone still reading
a page they opened earlier isn't seen. Install it once (`deploy.sh` restarts it after copying a new `stats.py`):

```bash
sudo cp ~/sarfeh/src/deploy/sarfeh-site/sarfeh-stats-live.service /etc/systemd/system/ \
  && sudo systemctl daemon-reload && sudo systemctl enable --now sarfeh-stats-live
journalctl -u sarfeh-stats-live -n 20
```

## Price changes

Whatever a refresh changes is kept as an event in `state/price-changes.json` and published as
`/sarfeh/changes.json`; the price page shows the newest under "Latest price changes".

To also post each change to a Telegram or Bale channel, make a bot (@BotFather on either), add it to the channel as
an admin, and put its token and the channel in `~/sarfeh/state/notify.json` (readable only by you):

```json
{"telegram": {"token": "123456:ABC...", "chat_id": "@your_channel"},
 "bale": {"token": "...", "chat_id": "@your_channel"}}
```

Either service can be left out. From the next refresh, every new event is posted once: a few lines of Persian and a
link to the price page. Events older than a day and a half are never posted, so a new channel doesn't start with old
news, and a post that fails is tried again on the next run.

## Prices

`sarfeh-prices.timer` runs the refresh at 03:15 and 15:15 Tehran time. To see what the last runs did, and to run one:

```bash
journalctl -u sarfeh-prices -n 80
sudo systemctl start sarfeh-prices
```

A provider whose prices moved more than the guardrail allows is held: the log says so, and nothing changes until
someone checks the page and approves it:

```bash
~/sarfeh/venv/bin/python ~/sarfeh/src/scripts/refresh_prices.py --state ~/sarfeh/state/prices-state.json \
  --out ~/sarfeh/www/prices.json --only iranserver --approve iranserver
```

ArvanCloud blocks automated reading, so its prices come from a reviewed price file: someone opens its pricing page,
copies the prices into a file in `data/price-files/` (see [docs/provider-adapters.md](../../docs/provider-adapters.md)),
and after `git pull` in `~/sarfeh/src` applies it:

```bash
~/sarfeh/venv/bin/python ~/sarfeh/src/scripts/refresh_prices.py --state ~/sarfeh/state/prices-state.json   --out ~/sarfeh/www/prices.json --import ~/sarfeh/src/data/price-files/arvancloud-2026-12-16.json
```

The page marks a price as old 14 days after it was read, so this needs doing about twice a month. If any other
provider's page can't be read, its last good rows stay, with the date they were read.

## Performance

`sarfeh-performance.timer` runs `scripts/update_performance.sh --on-server` every hour at about :20. It reads every
server in [performance-servers.json](performance-servers.json) over SSH (`fetch_from`, a host in `~/.ssh/config`),
keeps the results in `~/sarfeh/state/bench/`, and rewrites `~/sarfeh/www/performance.json`. On each test server the
site server's key belongs to the user `sarfeh-results`, and it may only send the results folder: no shell, no other
command, no forwarding. The test servers hold no key to anything. A test app on a container platform
(`deploy/paas-bench`) is read over HTTPS instead (`fetch_url`, its `/results.tgz`; `fetch_via` names an SSH host that
fetches it, where this server can't reach the address), and its results are kept under its label. A server marked
`"finished": true` isn't read: the results already kept for it are its figures for good
([When a test ends](../../docs/performance-tests.md#when-a-test-ends)), so don't clear `~/sarfeh/state/bench/`.

```bash
journalctl -u sarfeh-performance -n 40
sudo systemctl start sarfeh-performance
```

A new test server, from a laptop that can log in to it with sudo (it installs the test and its schedule, and lets
the site server read the results):

```bash
scripts/setup_bench_server.sh SSH_HOST LABEL      # e.g. hostiran-2-4-50
```

Then add it to `performance-servers.json` with `fetch_from: SSH_HOST`, push, and `git pull` in `~/sarfeh/src`. The
units, once: `sudo cp ~/sarfeh/src/deploy/sarfeh-site/sarfeh-performance.* /etc/systemd/system/ && sudo systemctl
daemon-reload && sudo systemctl enable --now sarfeh-performance.timer`.
