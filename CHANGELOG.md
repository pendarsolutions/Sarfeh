# Changelog

All notable changes to FinOps agent. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow [Semantic Versioning](https://semver.org/). Until 1.0, a minor version can change behaviour.

## [Unreleased]

### Added

- **Customers' experiences of a provider**, a tab of the price page (`?view=experiences`): a customer says what they
  run there and for how long, gives three marks out of five (stability, support, no billing surprises) and writes a
  few lines. Nothing is shown before the owner has read it on the admin page; a filter flags insults, accusations,
  links and contact details for that reading, through spacing, spelling and Latin-letter tricks. A provider can
  answer under an experience, and its answer waits for the owner too. No address is stored, only a keyed hash of it.
  See `docs/customer-experiences.md`.
- **Sepehr Sabz** (سپهر سبز), which asked to be listed: its six Iran VPS plans, sold over three uplinks (TIC,
  Asiatech, Respina), read from its store's plan pages. Its plans come with 10 or 20 GB of disk and more is bought
  per GB on the order form, so the reader asks that form for its summary: the price of a GB of disk (5,000 Toman),
  the 10% VAT and the IPv4 at no cost come from there. Shared resources are as Sepehr Sabz stated them in writing;
  which direction its 50 GB of traffic counts isn't stated.
- **Disk added to a plan at the provider's stated price.** A plan whose disk is smaller than the size asked for is
  no longer left out when the provider sells more disk for it at a stated price a GB: the extra is a priced line,
  the offer shows the disk it then has, and the price page says how much of the figure is extra disk.
- **A TrustHost test server** on the performance page: 2 vCPU, 4 GB, 80 GB (the size of its آغاز plan), paid with
  credit TrustHost gave, which the page says. The site server reaches it over SSH directly, without the relay.
- **Container platforms (PaaS) on the price page, in a tab of their own** (`?view=paas`), never ranked against
  servers: an app there runs in a container, with no root and no IP of its own. Plans are grouped by vCPUs and not
  ranked, since plans with the same vCPUs differ in memory. The tab lists Liara's PaaS plans (Basic service level,
  disk included, traffic terms not published) and **PaastaCloud** (پاستاکلود), new: five app plans (Basic 250m CPU /
  256 MiB, 390,000 a month, to Ultra 4 cores / 8 GiB, 4,990,000), read from its pricing page. Its plans cost the same
  in every region; traffic has no separate charge, each plan states a network speed (20 Mbps, Ultra 50), and
  persistent disk is bought apart, per GiB by region, which the tab lists (20,000 to 40,000 a month). VAT and CPU
  class aren't stated. `prices.json` has a `paas` part; the server table and its provider list are unchanged.

- **A Mahan Cloud test server** on the performance page: 2 vCPU, 4 GB, 40 GB (the size of SSD40-4-2-200), paid
  with credit Mahan Cloud gave, which the page says. `setup_bench_server.sh` now adds the results user to a
  server whose SSH lets in only listed users (Mahan's image allows only root), keeping the others allowed.
- Logos for Mahan Cloud, Asiatech and Ferdowsi Cloud beside their names, made like the others from each one's own
  icon (Asiatech's is cloud.ir's, without its wordmark).
- **Ferdowsi Cloud** (ابر فردوسی): its four ready cloud server plans in Mashhad (2 cores / 4 GB / 25 GB to
  8 / 16 / 100), read from the public plans API its price page uses, in Rial. Billing is hourly and the monthly
  price is 720 hours. Each plan includes one IP and unlimited traffic under fair use; no fair-use limit is stated,
  so a quote includes the traffic and says so. VAT, CPU class and disk class aren't stated and stay unknown.
- **Asiatech** (آسیاتک), from cloud.ir, its cloud: six VPS plans (1 core / 1 GB / 25 GB to 24 / 64 / 320), each with
  150 GB of base traffic a month and one free IP, read from the tariff page in Rial. Asiatech's terms add VAT at the
  tax authority's rate without giving it, so the price page says these figures are before VAT
  (`vat_rate_not_stated`). Its cloud server packages are left out until their traffic charge has a unit. The plain
  search pages now word Aviato's VAT condition too, which they left out.
- **Mahan Cloud** (ابر ماهان): its eleven Iran VPS plans (2 cores / 2 GB / 20 GB to 8 / 24 / 200, and GOLD), read
  from the price table on cloud.mahannet.ir/vps/iran/. Each plan's monthly traffic is its quota; the page doesn't say
  which direction it counts or what traffic beyond it costs, nor VAT, datacenter, IPv4 or CPU class, so those stay
  unknown. The 3- and 6-month prices are kept, never applied. Its homepage showed the 2-core 20 GB plan at 662,000 in
  one slider; the table and its own 3- and 6-month prices say 622,000, which is what's listed.
- **The owner hears when a provider stops reading.** The price reader keeps each provider's run of failed reads
  (`read-health.json` beside its state). A provider with a good read on record that fails three runs in a row, a read
  held for review, and a read that removes more than half of a provider's rows are logged as
  `{"alert": "price_read", ...}` and sent to the owner on Telegram when `admin-notify.json` is set up; again weekly
  while a failure goes on, and once when it reads again. The admin page lists each provider's last read and its failing
  run with the error. Server.ir had failed for ten days unnoticed.
- **Six more server tests** (`sarfeh-bench.sh` version 2), on the performance page and in the test policy:
  whether a server reaches the services a deployment needs (GitHub, ghcr.io, Docker Hub, PyPI, npm, Go modules,
  Google, the Ubuntu archive, Let's Encrypt, Hugging Face), with a service that refuses it (403/451, as with
  sanctions), Iran's filter page and a DNS that sends many services to one proxy each told apart; how long the
  server's own DNS takes for a popular name and a new one; upload speed to Cloudflare; encryption on one core
  (AES-256-GCM and ECDSA P-256 signatures, the work of HTTPS); a database-like disk mix (70% random reads, 30%
  random writes); and the slowest second of the all-cores CPU test, which shows a speed that drops mid-work.
  Services and DNS are checked every ten minutes with the other light tests; the rest every three hours. The first
  checks found Docker Hub refusing ParsPack's and Liara's servers, and HostIran's DNS sending ten of the eleven
  services, Docker Hub included, through one proxy address.
- **Aviato**, which asked to be listed: its four cloud server plans (Starter 2 vCPU / 4 GB / 30 GB to Enterprise
  16 / 32 / 250), read from the public plans API Aviato gave us (aviato.ir/api/v1/plans, no key, in Rial). Each
  plan includes a monthly quota of incoming traffic in GiB; outgoing traffic has no volume charge; beyond the quota
  Aviato's published 900 Toman a GiB is priced. One IP address comes with each plan. Its RouterOS plan, a router
  image absent from aviato.ir/pricing, is left out.
- **Aviato's datacenter, CPU, disk and tax terms**, as Aviato stated them in writing on 2026-12-14 (its API has
  none): its own datacenter in Kerman, shared vCPUs, SAS SSD or NVMe disks in RAID, and VAT of 10% that isn't
  charged to individual accounts unless the customer asks. The price page shows them, with a line saying VAT applies
  only on request (no VAT is added to the price) and one naming the terms that are Aviato's written statement.
- **HostIran's traffic, IPv4 and CPU terms**, as HostIran stated them in writing on 2026-11-29 (its price API
  has none): download traffic is free and billed at 1,000 Toman a GB only under its abuse policy, upload is
  free, the first IPv4 is free, and CPUs are dedicated. Its plans are now priced exactly, and the price page says
  these terms are HostIran's written statement instead of "priced without traffic".
- **TrustHost: both datacenters, shared vCPUs and an included IPv4**, as its price feed now states: each plan can be
  ordered in Fanap and Respina (Tehran), its vCPUs are shared, and one public IPv4 comes with it at no cost. A plan
  row with `ipv4_included` prices that address as an included line instead of assuming it, and the price page says
  "One IPv4 included with the plan at no cost". A quota of incoming traffic with free outgoing traffic now reads that
  way on the price page ("200 GB of incoming traffic a month; outgoing traffic is free"), from the offer's new
  `included_traffic_direction` and `outbound_traffic_free`.
- **TrustHost's four new plans**: اخگر (1 vCPU / 1 GB / 25 GB), سکان (16 / 32 / 400), فراخ ۳+ (8 / 32 / 300) and
  فراخ ۵+ (16 / 64 / 500), 25 plans in all, from the feed as served on 2026-11-28.
- **HostIran's other Iranian clusters**: 124 plans from its price API instead of the 17 of its Beheshti professional
  cluster: the enterprise (G9) and economy (G8) clusters, enterprise with economy disks, enterprise plus with NVMe,
  and the professional cluster with NVMe in Beheshti, Mashhad and Ahwaz. Each plan's name says its cluster, so the
  price page shows HostIran's cheapest plan for a size from any of them. Its offers carry the cluster, and the
  hardware generation only where HostIran's API states it.

### Changed

- **"Right now" in the admin panel** (`/sarfeh/admin/visits/live.html`, and a count beside its link on the price
  submissions page): who opened a page in the last 5 and 30 minutes, a column a minute, what they are on, where they
  came from, and each visitor as a row of the pages they opened, refreshed every 20 seconds by
  `sarfeh-stats-live.service` (`stats.py --live`), which reads the log nginx is still writing. No address and not
  even the day's hash reaches the page; the state keeps 30 minutes of hashed lines for it, and the owner is left out.
- **Visits count every page of the site**: the performance page, the submission form, the documentation and the
  plain size and provider pages were not counted before 19 December 2026, only the home and price pages.
- **The performance page draws each measure instead of tabling it.** Every measure is a card with a bar per server
  (its typical value) and a thin mark at the bad end of its week, says its unit and which way is better, and gives
  the exact figures on a tap or under the pointer; servers keep the same order on every card, which is the data's,
  not a ranking. Servers can be narrowed to the ones being weighed (`?servers=a,b`, so a comparison can be shared),
  the section links stay at the top of the screen, the developer services are a grid that shades only problems,
  and the former tables are one switch away (`?view=table`). Nothing sideways to scroll on a phone.
- **ArvanCloud's prices read again** on 2026-12-16 (`data/price-files/arvancloud-2026-12-16.json`), from its page saved
  in a person's own browser: traffic entering an Iranian cloud server beyond the free 250 GB a month went up, from
  1,800 / 1,200 / 1,050 Toman a GB to 2,500 / 1,700 / 1,500 (up to 10 TB / to 100 TB / beyond). Every other price was
  unchanged. A test now applies every reviewed price file to the catalog.

### Fixed

- **Server.ir's and Liara's prices weren't read.** Server.ir's page moved each plan's price to a new attribute
  (`data-price-values`, plain numbers) and its traffic notes under a new heading, so every read from 2026-12-06 failed
  with "product cards found but none had a price" and the price page kept the prices of 2026-12-05. Liara's page
  turned its plans into a table under a header row, so every read from 2026-12-15 failed. Both layouts are read now,
  the old ones too. Server.ir's page lists 10 plans (it listed 36: the Asiatech, Pars Online and bigger Pardis plans
  are gone); the four still listed kept their prices. Liara's prices hadn't moved. Its PaaS and DBaaS now have service
  levels; the page as served shows the Basic level, so those rows are Basic's (`service_tier`), and a page that
  shows another level first fails the read.
- **The landing page's price chart showed bigger plans as if they were the size asked.** It followed 2 vCPU, 4 GB
  and 50 GB of disk, a size four providers sell no plan of, so their bars were their next plan up (Aviato's and
  Liara's 4 vCPU / 8 GB, for example) under the label "2 vCPU, 4 GB", with only a name and a price; its "dearest:
  6.6 times the cheapest" compared a 4 vCPU plan with a 2 vCPU one. Aviato pointed this out. The chart now follows
  2 vCPU, 4 GB and at least 25 GB of disk, which all ten providers sell, says under each bar which plan the price
  buys and its own vCPUs, memory and disk, and tags a plan with more vCPUs or memory than asked. The price page
  opens on the same size.

## [0.6.1] — 2026-11-25

### Added

- **HostIran**, the first provider that asked to be listed: 14 cloud server plans (General Purpose, Memory Optimized
  and CPU Optimized), from the plan table HostIran sent. Its traffic terms aren't published yet, so the engine
  doesn't price the plans exactly; once they are, they arrive through Sarfeh's price service, without another
  release. Its price API comes next, once it answers outside a browser.

### Changed

- The price page says when a provider sells a plan of the size asked for but hasn't published a term its price
  depends on (traffic, mostly), instead of saying it has nothing that size.
- The release carries the catalog of 25 November 2026, HostIran included.

## [0.6.0] — 2026-11-24

One price catalog for every installation: read by Pendar, signed, and served from a mirror in Iran and one outside.

### Changed

- **Prices come from Sarfeh's price service.** An installation no longer reads the providers' sites itself: Pendar
  reads them twice a day, signs the catalog and publishes it on two mirrors (in Iran and outside). The installation
  takes a token when it's installed, checks every hour, tells admins when new prices are out (dashboard, email,
  Bale), and applies them when an admin updates (Catalog → Update prices, or `sudo sarfeh prices update`); with
  `PRICE_AUTO_UPDATE=true`, at once. Every catalog is checked against Pendar's key built into Sarfeh. A release
  carries the newest catalog, applied at the first start. `PRICE_SOURCE=scrape` keeps the old way
  (docs/price-service.md).
- A signed catalog's price move that the guardrails would hold is applied as reviewed by its publisher, instead of
  waiting for every installation's admin to approve the same change.

### Added

- `sudo sarfeh prices [status | check | update]`, and a Prices line in `sudo sarfeh status`.
- On the Catalog page, where prices come from and whether new ones are out; for admins, a notice on every page while
  new prices wait.
- The central service (`apps/relay`) serves the price catalog: tokens that work on both mirrors, per-installation
  and per-address limits, and only newer catalogs signed with Pendar's key are kept (deploy/hub). Its API, with curl
  examples and how to check a signature: docs/price-service-api.md.
- The release carries the catalog of 24 November 2026 (`data/feed`), with every provider read that day.

### Fixed

- Approving a held price update failed: the held rows were stored with a computed field the catalog refused.

## [0.5.0] — 2026-11-24

What users of the price page asked for: the conditions behind each figure, a record of price changes, and what can
be known about the hardware under a plan.

### Added

- **A record of price changes.** Whatever a refresh of the public table changes (prices and sizes that moved, plans
  that appeared or left) is kept as an event, published as `changes.json` and shown on the price page's second tab:
  a filter by provider, and for each change a table of plan, before, after and percent. With a bot token and a
  channel in `notify.json`, each event is also posted once to Telegram and Bale (`scripts/price_feed.py`).
- **CPU models reported by users** (`data/hardware/cpu-reports.json`) appear beside the plan they were found on, with
  the report's date; a stand-in name such as `QEMU Virtual CPU` is shown as "the host hides the CPU model".
- **Servers: the CPU model, and the CPU time the host takes away.** The collector (version 2) also reads the
  processor's model name and clock speed and the "steal" counter. The Servers page shows the 95th percentile of
  steal and warns from 10%, a sign of an oversold host. CPU use still includes stolen time, so a starved server is
  never advised to shrink. Servers added earlier keep the old script until the setup command is run on them again;
  the page says so.

- **The price page says what each figure assumes or leaves out:** an IPv4 address that is assumed to come with the
  plan (or its price, where the provider charges one), a price that is for 30 days, and ParsPack's setup fee equal to
  7 days. These were in `prices.json` as English notes and never shown. Each offer now carries `conditions`, ids the
  page words in Persian and English.
- The price page says when a provider doesn't state whether its CPU is shared or dedicated, and that it compares
  prices and published specs, not network quality, support or uptime. A link asks readers to report their server's
  CPU model (a new issue template).
- **ArvanCloud prices of 24 November 2026** as a reviewed price file (`data/price-files/`): about 20% above the
  catalog's June prices. `scripts/refresh_prices.py --import FILE` applies such a file to the public table through
  the same guardrails as a read; an installation takes it with `price-import`.
- CI opens the built website as a 320px and a 360px phone and fails if a page is wider than the screen
  (`scripts/check_page_widths.py`).

### Fixed

- **ParsPack prices stopped updating** on 24 November, when one of its datacenters listed its control-panel
  licences at another price: the read compared whole tables. It now compares the CPU, memory and disk prices it
  reads.
- Server.ir's retired IRAT plans no longer raise a warning on every read.

## [0.4.0] — 2026-11-18

The product is called Sarfeh (صرفه), with a public price page that stays current, a spend ledger, owners and
budgets, and a public demo mode.

### Added

- **A public demo mode** (`DEMO_MODE=true`, for an installation of its own): anyone who opens the dashboard lands
  in a sample workspace without signing in and can look at every page, and every change is refused in one place
  in the API. See [docs/demo.md](docs/demo.md).
- **A public price page** on the website (`site/`, at `/prices/`): pick a server size and see what each provider
  charges for it, cheapest first, with the plan you get, its traffic terms, the page the price was read from and
  the date. `scripts/build_price_table.py` writes the table (`site/public/prices.json`, also offered as a download)
  from the price catalog, and a test fails when that file is out of date.
- **Spend:** a new page for what you actually paid. Record each payment by provider and month (months are Solar
  Hijri, as Iranian providers invoice), as a payment or a wallet top-up, in Toman or Rial; or name a vendor the
  catalog doesn't have. The page shows each month's total and its change from the month before, a month-by-month
  chart by provider, and the payments behind each month.
- **Invoices go to the spend ledger.** An uploaded invoice, on the Spend page or to build an inventory, becomes a
  payment to check: its provider, the amount due (converted from Rial) and the month it was issued are read off it.
  It counts once someone confirms it, and the same file uploaded twice is one payment.
- **A monthly estimate.** On the 1st of each month (and when an inventory is first confirmed) its confirmed setup is
  priced, with the VAT a provider states, and kept as that month's estimate. Past months' estimates never change;
  this month's can be taken again from the Spend page.
- **Estimated against paid,** per month and per provider. A gap over 10% is flagged (paid more, paid less, a provider
  not in the setup, or a provider with nothing paid), with what usually causes it.
- **Import spend history from CSV** (month, provider, amount; optionally currency, paid on, reference and note), in
  Persian or English headers and digits. Every row is checked first; if one is wrong, nothing is imported and each
  problem is listed with its row number.
- The sample workspace comes with three months of sample payments, and deleting it removes them with its estimates.
- **Teams as owners.** Admins add teams (or projects) in Settings; each resource, server and payment can name the
  team that owns it. A resource's team isn't a pricing input, so setting it never asks for the inventory to be
  confirmed again. Servers pass their team on to the inventory made from them, and a spend CSV can have a team column.
- **Cost by team (showback),** each month: a payment with a team is that team's; one without is shared out by each
  team's part of that provider's estimate; what can't be shared stays on its own **Unallocated** line. Every line
  adds up to exactly what was paid.
- **Budgets** for the whole organization and for each team: paid so far this month against each, and a projected
  month-end (the largest of paid so far, this month's estimate and last month's total).
- **Budget alerts** by email or Bale at 80% and at 100%, each once a month, in the organization's language.
- **Unusual changes:** a provider or team whose month moves by more than a set percent (30% by default) and amount
  (1,000,000 Toman) from the month before is shown on the Spend page, and last month's arrive as an alert on the 5th.
- **The setup estimates come from** is chosen once in Settings (by default the one confirmed last, preferring a
  real setup to the sample), so the Spend page, budgets and alerts all use the same one.

### Changed

- **The public price table is live.** `scripts/refresh_prices.py` reads every provider's page with the same adapters
  and guardrails as an installation, keeps each provider's last good prices when a page can't be read, and writes
  `prices.json`; on pendarsolutions.ir/sarfeh/ it runs twice a day (`deploy/sarfeh-site`). A price read more than 14
  days ago is marked on the page.
- **The product is called Sarfeh** (صرفه): the dashboard, its emails and reports, the website and the README. The
  website can be built for a folder (`SITE_BASE=/sarfeh/`).
- The dashboard opens in a given language with `?lang=en` or `?lang=fa` in its address.
- **The command is `sarfeh`:** `sudo sarfeh status`, `sudo sarfeh upgrade` and so on. `finops-agent` still works as
  another name for it, and an installation that upgrades gets the new name without running the installer again. The
  install folder (`/opt/finops-agent`), the Docker project and the image names are unchanged, so existing data stays
  where it is.
- The repository is now **pendarsolutions/Sarfeh**; links to the old name redirect.
- **Editing an inventory no longer takes its cost pages away.** Costs, savings, comparison and reports keep using
  the version confirmed last, with a note, until the changes are confirmed.

### Fixed

- **IranServer prices were read with CPU and memory swapped** after its page moved the memory column ahead of the
  CPU column: NGP-large80 came out as 32 vCPU and 4 GB. Columns are now found by their headers.
- **Chabokan's cheapest plan («ارزان», 1 vCPU, 2 GB) was missing:** a hosting package just before it on the page made
  both unreadable. Chabokan's Mashhad plans are gone from its page, so they no longer count as expected.
- **MobinHost plans whose capacity is used up** («ظرفیت به پایان رسید») counted as available. They are sold out, and
  the price page leaves out plans that aren't available.

## [0.3.1] — 2026-11-16

### Fixed

- **Background jobs failed on 0.3.0 installations:** price updates (so "Update now" under Integrations returned an
  error) and server collection. The 0.3.0 image picked up a new release of Celery's queue library, kombu 5.7.0,
  which needs a package it doesn't install. Every dependency is now locked in `constraints.txt`, and CI builds the
  image and has its worker take a job through Redis.
- **An inventory couldn't be deleted.** It now has a Delete button. Deleting the sample workspace also removes the
  sample engineer day rate it set, so you really start over.
- **The sample workspace showed a developer's note** in English. It now explains itself in Persian or English and has
  a Persian name, and Settings labels its day rate in the reader's language.
- **A 100% confidence showed as 00%** on the review page: the number now fits inside its ring.

### Added

- `finops-agent doctor` checks that the background worker answers, not only that its container runs.
- Starting a price update while the worker can't be reached says so, instead of failing with error 500.

## [0.3.0] — 2026-11-09

A team can now run its own installation without touching the database, and the interface follows the Pendar design
system.

### Added

- **One-line install:** `curl -fsSL https://github.com/pendarsolutions/Sarfeh/releases/latest/download/install.sh | sudo bash`.
  Each release attaches a one-file, readable `install.sh` that needs nothing else. In a terminal it asks for the
  domain, port, nightly backups, email and Bale; with options (`--domain`, `--set KEY=VALUE`, `--yes`...) it asks
  nothing, for scripts and Ansible.
- **The `finops-agent` command** runs an installation: `status`, `doctor` (checks DNS, the certificate, disk,
  backups and updates, and says how to fix each problem), `config set/get/unset/keys` (checks values, keeps secrets
  out of shell history, restarts only what changed), `address`, `upgrade` (backs up first; works offline with
  `--bundle`), `logs`, `restart`, `backup`, `restore`, `reset-password`, `test-alerts`, `uninstall`.
- **Behind your own reverse proxy:** `--proxy https://finops.example.ir --listen 127.0.0.1:8080` serves plain HTTP to
  nginx, Traefik or a load balancer that already handles HTTPS.
- **First-account setup:** a fresh installation opens on creating the owner's account.
- **Backups.** A nightly backup at 03:30 that keeps the newest 14, and one command to back up or restore
  (`/opt/finops-agent/backup.sh`). A backup holds the database, the uploaded invoices and the settings with the keys
  that decrypt stored SSH keys. A restore asks first, backs up the current data before changing anything, and keeps
  the settings that belong to the machine. `--no-daily-backup` turns the nightly backup off.
- **Getting back in.** With email set up, "Forgot your password?" sends a one-time link that works for 30 minutes.
  Without email, an admin sets a temporary password, and a server command resets a locked-out owner's password.
- **Members.** Admins change roles and remove members. They manage only roles below their own, and nobody changes
  their own membership. Removed members lose access at once and can be added back.
- **Change your password** under Settings. It signs you out everywhere else.
- **Motion** from Pendar's motion guideline. The wordmark is laid brick by brick, page blocks arrive in reading
  order, and chart bars are laid instead of stretched. With reduced motion turned on, everything is in place at once.

### Changed

- **An installation serves the dashboard only.** The landing page and the public "how it works" page moved to the
  public website, a separate project in `site/` with the install command and links to the code. Signed-out visitors
  get sign-in, and old `/welcome` and `/how-it-works` addresses redirect.
- Every `FINOPS_` setting in `/opt/finops-agent/.env` now reaches the app, so new settings need no compose change.
- **Pendar design system** (version 3): Estedad replaces Vazirmatn, with Pendar's colours, icons, wordmark and
  loader. Dark mode follows the system.
- **Solar Hijri dates** throughout the Persian interface (۱۴۰۵/۰۸/۱۷), with moments shown in the reader's time.
- **The Persian report is Persian:** headers, status words, Persian digits and separators, and Solar Hijri dates.
- Price update statuses are written out ("Updated", "Held for review") instead of `OK` and `FAILED`, and common
  error messages appear in Persian.
- Form fields line up at the top, with each form's button on its own row.
- The installer writes `FINOPS_PUBLIC_URL` (used for links in emails) and remembers the address in
  `FINOPS_ADDRESS`.

### Fixed

- Running the 0.2.0 installer again without `--domain` switched a domain installation to its IP address.
- `sudo ./install.sh` failed with "Permission denied" on a fresh clone: the scripts weren't executable in git.
- A password change didn't end sessions that were already signed in.
- On a development server, the welcome tour opened on every page load, even after it was dismissed.

### Upgrading

Run the new installer as before. The database is upgraded when the app starts, the nightly backup is set up, and
`FINOPS_PUBLIC_URL` is added to your settings from your domain or IP address.

## [0.2.0] — 2026-11-05

First public release.

### Added

- **Server monitoring.** Add servers from the dashboard and their real CPU, memory and disk use is read over SSH. The
  key can run only one read-only script, server identities are pinned, and a changed identity stops collection until
  an admin approves it. The Servers page shows each server's cost, unused capacity and renewal date.
- **Installer that works next to other services.** If ports 80 and 443 are taken, it picks a free port and leaves
  the existing services alone. It also takes a registry mirror, and an offline bundle is attached to every release.
- **More providers with automatic prices.** Scrapers for Chabokan, MobinHost and ParsPack, checked twice a day.
  ParsPack is priced exactly from a server's specs using the daily price table behind its official calculator.
  ArvanCloud prices are updated from reviewed price files, because its site blocks scraping.
- **Alerts** by email and Bale for price changes, failed updates, price moves held for review, and renewals.
- **Shared, signed price catalog,** so one installation can scrape for the others.
- **"How it works" page** that explains every calculation with worked examples. Tests check every number on it.
- **Plain-language suggestions.** Each one says what changes, what to ask the new provider before moving, and how
  long a move takes to pay for itself.
- Release workflow: tests, an offline bundle with checksums, and images on GitHub Container Registry for every tag.

### Changed

- Renamed to FinOps agent. Consulting referrals and unused credential storage were removed.
- Apache-2.0 license, contributor guide, security policy and an issue template for reporting a wrong price.
- Safer defaults: development ports listen only on your own computer, sign-up closes after the first account, and
  sign-in is rate limited.
- The Persian interface no longer shows raw field names, internal codes or JSON, and the Vazirmatn font is bundled
  instead of loaded from Google Fonts, which is unreliable from Iran and doesn't work offline.
- The Compare table shows only the rows where an option differs from your current server.
- CI runs on every push and pull request.

### Fixed

- Re-importing the starting catalog on restart overwrote newer scraped prices.
- A sync that found unchanged prices didn't count as a check, so prices read twice a day were shown as getting old.
- Upgrades kept serving the old Caddy configuration.
- An offline bundle couldn't be built on Windows, and a bundle built at another version or image prefix looked for
  images it didn't contain.

### Known limitations

- Prices are public list prices. Discounts, negotiated rates and fees not on the price page aren't included, and the
  totals haven't yet been checked against many real invoices. Please [report a wrong price](../../issues/new?template=wrong-price.md).
- When a provider changes a plan's specs but keeps its name, a server bought on the old plan is priced at the new
  plan's price, and the app doesn't warn about the mismatch yet.
- Price guardrails hold a sync for review when the median price moves more than 25%. A single plan that jumps is
  applied without review.
- ArvanCloud: no hourly proration rule, traffic direction unverified, prices updated by hand.
- Plan-based providers rarely publish prices for extra traffic, extra disk or extra IPv4 addresses. Those parts show
  as price unavailable, and one IPv4 address is assumed to be included (the quote says so).
- ParsPack's calculator doesn't price traffic or IPv4, and its one-time setup fee isn't part of the monthly figure.
- Liara PaaS and DBaaS traffic and Liara extra disk prices are unknown. Server.ir term discounts are unverified and
  never applied. Providers' invoice rounding rules are unknown, so the engine doesn't round.
- Downsizing suggestions need 14 days of measured usage.

## [0.1.0] — 2026-10-04

Internal MVP build. It was never published; the sections below record how it was built.

### Phase 0 — Bootstrap ✅
Monorepo layout, Docker Compose (Postgres 16, Redis, API, worker, beat, web), Alembic migration
(+ Postgres immutability triggers), idempotent seed import, JWT auth with orgs and roles, GitLab CI
(lint, tests, Postgres migration + double seed, web build, images), `.env.example`, health/readiness,
JSON logs.

### Phase 1 — Pricing core ✅
Versioned catalog (close + insert, never overwrite), Decimal-only engine with component / Liara plan /
fixed-SKU / discovery-only strategies, tax as a separate line, PRICE_UNAVAILABLE semantics, golden tests
for every seeded provider family and hypothesis property tests.

### Phase 2 — Inventory ✅
Guided builder API, review/confirmation gate with required-field rules per pricing shape and
"I don't know" acknowledgement, immutable quotes, source freshness (incl. Jalali price dates).

### Phase 3 — Comparison + recommendations ✅
Equivalence engine (hard constraints, weighted fit, confidence caps, explicit differences, Iran-only
default), REC-001..005, non-double-counted avoidable spend.

### Phase 4 — AI ✅
Chat → InventoryDraft (Claude structured output, or deterministic fa/en parser offline), invoice
(PDF/CSV) → draft with Rial/Toman detection and redaction, tool-calling advisor with numeric guard and
template fallback, `ai_runs` logging, per-user rate limits.

### Phase 5 — Provider sync ✅ (with one documented blocker)
Live parsers for Liara, Server.ir, IranServer against real pages; ArvanCloud blocked by a bot
challenge (fails visibly); guardrails + quarantine approval; nightly Celery schedule.
Live sync on 2026-10-04: Liara 23 rows / 0 changes, IranServer 5 / 0, Server.ir 24 / 5 changes
(IRFH download now metered at 1,600 Toman/GB; IRFH80612 delisted).

### Phase 6 — Pilot hardening (partial)
Done: bilingual HTML report, audit log, demo workspace, upload validation/signed URLs/retention,
encrypted read-only credentials, structured logs, deployment docs.
Web UI: all 9 sections, fa (RTL) / en, review table, compare matrix, catalog with history, advisor panel; smoke-tested against the live API and rendered at 390 px width.
Not done: PDF report (phase 2 by spec), OIDC, external alert routing (alerts are structured ERROR logs),
load testing. (pytest runs on SQLite; the Postgres path — migration, triggers, seed, full API flow, Celery sync — was verified via docker compose.)

### Definition of Done

| # | Item | Status |
|---|---|---|
| 1 | Import seed catalog | ✅ `make seed-pricing` (idempotent; tested) |
| 2 | Manually create an Iranian inventory | ✅ builder API + UI |
| 3 | Must confirm before analysis | ✅ 409 until confirmed; edits un-confirm |
| 4 | Exact costs for supported rows | ✅ golden tests |
| 5 | Compare a VM against alternatives | ✅ |
| 6 | Show why an alternative is / is not equivalent | ✅ constraints + differences + rejected list |
| 7 | Evidence-backed opportunities | ✅ |
| 8 | Chat → draft in Persian or English | ✅ (offline parser and Claude path) |
| 9 | Invoice → draft with uncertainty | ✅ PDF/CSV; images need OCR (not available — returns a clear 422) |
| 10 | AI cannot produce an unsupported number | ✅ guard + tests |
| 11 | Every price has source/freshness | ✅ |
| 12 | Sync failures visible | ✅ |
| 13 | Unit/golden tests pass | ✅ 117 Python tests + web typecheck/build |
| 14 | Full stack with one command | ✅ `docker compose up --build` verified: Postgres 16, Redis, api, worker, beat, web |
| 15 | README: setup, architecture, production deployment | ✅ |
