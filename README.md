<div align="center">

# Sarfeh (صرفه)

**Know what your Iranian servers really cost, and where you can safely pay less.**

Open-source cost management for startups and small teams using Iranian cloud and VPS providers.
Install it on one server and see the real cost and usage of all of them.

[![CI](https://github.com/pendarsolutions/Sarfeh/actions/workflows/ci.yml/badge.svg)](https://github.com/pendarsolutions/Sarfeh/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/pendarsolutions/Sarfeh)](https://github.com/pendarsolutions/Sarfeh/releases/latest)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB.svg)
![Status: early](https://img.shields.io/badge/status-early-orange.svg)

[Prices page](https://pendarsolutions.ir/sarfeh/prices/) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Providers](#supported-providers) · [Roadmap](#roadmap) · [فارسی](#فارسی)

</div>

<p align="center"><img src="docs/images/overview.png" alt="Overview: the monthly cost, the possible saving, cost by provider and environment, and the top three suggestions" width="900"><br><sub>The sample workspace. The interface follows the Pendar design system, in Persian (right to left) and English.</sub></p>

---

## Iranian cloud prices, side by side

Not ready to install anything? The [prices page](https://pendarsolutions.ir/sarfeh/prices/) shows one server size at
every provider, cheapest first, read from each provider's own page twice a day, with the source and the date beside
every price, and what each figure assumes or leaves out. The table behind it is open:
[prices.json](https://pendarsolutions.ir/sarfeh/prices.json).

<p align="center"><img src="docs/images/prices.png" alt="The prices page: 2 vCPU, 4 GB and 50 GB at seven providers, cheapest first, each with its plan, traffic terms, source and the date it was read" width="900"></p>

Its second tab, [price changes](https://pendarsolutions.ir/sarfeh/prices/?view=changes), records every change those
reads find: which provider moved which plan, from what to what, and when.

<p align="center"><img src="docs/images/price-changes.png" alt="The price changes tab: a filter by provider, and for each change a table of plan, price before, price after and the percent" width="900"></p>

## Why Sarfeh?

Iranian providers price their services in very different ways: per component, per plan, per hour or per
30 days, each with its own traffic rules. Comparing them by hand is slow, and it's easy to get wrong.

Sarfeh turns your servers, or just a description of your infrastructure, into exact costs, a like-for-like
comparison and savings you can check yourself. You don't need Terraform, tagging or cloud credentials.

- 🖥️ **One installation, all your servers.** Real usage is read over SSH with a key that can only run one read-only script.
- 🔔 **Hear about changes.** Get alerts by email or Bale when prices change or a renewal is close.
- 📒 **What you actually paid.** Record payments by month from invoices, wallet top-ups or a spreadsheet, and see
  them against what your setup should cost, with gaps over 10% flagged.
- 👥 **Who spent it, and budgets.** Give resources, servers and payments a team, see each team's cost every month,
  and get an alert when a budget reaches 80% and 100%.
- 🧮 **Numbers you can trust.** Every price and saving comes from tested code, and the AI never calculates one.
- 🔍 **Nothing is guessed.** A missing price shows as `PRICE_UNAVAILABLE`, never as an estimate.
- 📅 **Every price has a source.** Each one links to the provider's page and shows its date, and old prices are kept.
- ✅ **You stay in control.** You confirm your infrastructure before anything is priced.
- ⚖️ **Honest comparisons.** Differences in CPU, disk, traffic and datacenter are always shown.
- 🔌 **Works offline.** The AI features are optional, and the app runs without any external AI service.
- 🇮🇷 **Built for Iran.** Toman and Rial, Jalali price dates, and a right-to-left Persian interface, with English too.

## Quick start

**Install on a server:**

```bash
curl -fsSL https://github.com/pendarsolutions/Sarfeh/releases/latest/download/install.sh | sudo bash
```

It asks a few questions (or takes them as options, such as `--domain finops.example.ir`), then prints the address of
your dashboard. Open it, create the first account, and add your other servers from the **Servers** page.

From then on, the `sarfeh` command runs the installation:

```bash
sudo sarfeh status                                   # what's running, the address, backups, alerts
sudo sarfeh config set SMTP_HOST=mail.example.ir     # change a setting; it restarts what uses it
sudo sarfeh upgrade                                  # back up, then move to the latest release
sudo sarfeh doctor                                   # check everything, with how to fix it
```

If Docker Hub isn't reachable from your server, use the offline bundle from the
[latest release](https://github.com/pendarsolutions/Sarfeh/releases/latest), or
[a mirror](docs/installation.md#if-foreign-registries-are-blocked). The [installation guide](docs/installation.md) has
the rest, including running behind your own reverse proxy.

**Or try it on your computer** with [Docker](https://docs.docker.com/get-docker/):

```bash
cp .env.example .env
docker compose up --build
```

Open <http://localhost:8080> and sign in with the demo account, then choose **Load demo workspace**:

```text
demo@finops-agent.local / demo-password-1
```

> The demo account exists only in development mode, and this setup is reachable only from your own computer.

<details>
<summary><b>Run without Docker</b> (SQLite, Python 3.12+, Node 20+)</summary>

```bash
make install
make api      # http://localhost:8000/docs
make web      # http://localhost:5173 (in a second terminal)
```

On Windows without `make`, use `.\scripts\finops.ps1 <target>` with the same target names.

</details>

## How it works

```mermaid
flowchart LR
    A["Connect servers or describe them<br/>builder, chat or invoice"] --> B["Review and confirm<br/>your infrastructure"]
    B --> C["Exact monthly cost<br/>with sources and dates"]
    C --> D["Compare providers<br/>and see the differences"]
    D --> E["Savings with risk,<br/>effort and evidence"]
    E --> F["Downloadable report<br/>in Persian or English"]
    C --> G["Record what you paid<br/>each month"]
    G --> H["Cost per team,<br/>budgets and alerts"]
```

1. **Add your setup.** Connect your servers, or use the guided builder, a chat message in Persian or English, or a
   PDF or CSV invoice.
2. **Confirm it.** An editable table shows anything uncertain, and analysis stays locked until you confirm.
3. **See your costs.** Each quote is saved permanently, with the catalog version and source of every line.
4. **Compare providers.** Plans must pass hard requirements before they count as equivalent. Low-confidence
   matches are marked `NEEDS_HUMAN_REVIEW`.
5. **Act on savings.** Recommendations cover scheduling, downsizing, migration payback and billing period, and
   say clearly when there isn't enough data to decide. Each one shows what changes and what to ask the new provider:

<p align="center"><img src="docs/images/suggestion.png" alt="A suggestion: the saving, what changes after the move, what to ask the provider, and when it pays off" width="640"></p>

6. **Track what you paid.** Record each month's payments by hand, from an invoice (its provider, amount and month
   are read off it, for you to check) or from a CSV of your history. On the 1st of each month the confirmed setup
   is priced and kept as that month's estimate, so the **Spend** page shows paid against estimated, with gaps over
   10% flagged.
7. **Own it and budget it.** Give resources, servers and payments a team. A payment without one is shared out by
   each team's part of that provider's estimate, and what can't be shared is shown as unallocated. Set a monthly
   budget for the organization and each team, and get an alert by email or Bale at 80% and 100%, or when a
   provider's or team's month jumps.

<p align="center"><img src="docs/images/spend.png" alt="The Spend page: paid this month and last, this month's estimate, budgets for the organization and each team, and paid month by month" width="900"></p>

## Supported providers

| Provider | Prices in the catalog | Automatic price updates |
|---|---|---|
| Liara | ✅ Exact | ✅ Scraper |
| Server.ir | ✅ Exact | ✅ Scraper |
| IranServer | ✅ Exact (General Purpose plans) | ✅ Scraper |
| ArvanCloud | ✅ Exact | ⚠️ [Updated by hand](docs/provider-adapters.md#updating-prices-by-hand), because the site's bot protection blocks scraping |
| Chabokan | ✅ Exact | ✅ Scraper |
| MobinHost | ✅ Exact | ✅ Scraper |
| ParsPack | ✅ Exact, priced from a server's specs | ✅ Scraper |
| HostIran | ⚠️ Plans and prices, but its traffic terms aren't published yet, so they can't be priced exactly | ⚠️ Its price API, which answers only browsers for now, so a copy saved from one is applied |
| TrustHost | ✅ Exact, including traffic beyond the plan | ✅ Its price feed, read from its billing system |
| Aviato | ✅ Exact, including traffic beyond the plan | ✅ Its public plans API |
| Asiatech (cloud.ir) | ✅ Exact within the plan's traffic, before VAT; the VAT rate, the traffic's direction and the price beyond it aren't published | ✅ Scraper (VPS plans) |
| Mahan Cloud | ✅ Exact within the plan's traffic; its direction and the price beyond it aren't published | ✅ Scraper |
| Ferdowsi Cloud | ✅ Exact, with unlimited fair-use traffic (no limit stated); VAT isn't stated | ✅ The public plans API its price page reads |
| PaastaCloud (PaaS) | ✅ Exact per app plan, traffic not charged; disk per GiB by region; VAT isn't stated. Container plans, listed apart from servers | ✅ The data in its pricing page |
| Sepehr Sabz | ✅ Exact within the plan's 50 GB of traffic, with disk added to the plan at its stated price a GB | ✅ Scraper (its store's plan pages and order form) |
| Abrha | ℹ️ Starting price only, never used for savings | ❌ |

Scrapers check official pages twice a day. If a page can't be read, or prices move too sharply, nothing is
applied and the problem shows up in the app.

Your installation doesn't run them itself: Pendar does, and publishes the result, signed, on
[Sarfeh's price service](docs/price-service.md), with one mirror in Iran and one outside. The installation checks every
hour, tells admins when new prices are out, and uses them once an admin updates (**Catalog → Update prices**, or
`sudo sarfeh prices update`). Every catalog is checked against Pendar's key before a price is used, and the service
gets only a token and your Sarfeh version. To read the providers from your own server instead:
`sudo sarfeh config set PRICE_SOURCE=scrape`.

Spotted a wrong price? [Report it](../../issues/new?template=wrong-price.md).

## Configuration

Settings live in `.env`, and [`.env.example`](.env.example) lists all of them. These are the main ones:

| Setting | Default | Purpose |
|---|---|---|
| `FINOPS_ENV` | `dev` | `dev`, `staging` or `prod`. Production won't start with default secrets. |
| `FINOPS_AI_PROVIDER` | `offline` | `offline` makes no external calls. `anthropic` uses Claude, if it's available to you. |
| `FINOPS_ALLOW_REGISTRATION` | `false` | Open sign-up. The first account can always register, and admins add the rest. |
| `FINOPS_INVOICE_RETENTION_DAYS` | `30` | How long uploaded invoices are kept before deletion. |
| `FINOPS_PRICE_SOURCE` | `sarfeh` | `sarfeh`: prices from [Sarfeh's price service](docs/price-service.md). `scrape`: read here from the providers' pages. |
| `FINOPS_PRICE_AUTO_UPDATE` | `false` | Use new prices from the price service as soon as they're out, instead of when an admin updates. |
| `FINOPS_CATALOG_URL` | none | Use a [signed price catalog of your own](docs/installation.md#sharing-one-price-catalog) instead. |

## Project layout

```text
apps/api        FastAPI service: auth, catalog, inventory, analysis, reports
apps/worker     Scheduled price updates, server collection, alerts and cleanup
apps/web        React and TypeScript dashboard: what an installation serves, and nothing else
site/           The public website (landing page and install command), deployed on its own; never installed
deploy/         What the installer puts on a server: the sarfeh command, the compose file, backups
packages/       Pricing, recommendations, scrapers, server monitoring, AI and invoice parsing, independent of the web framework
data/seeds      Starting price catalog and engine rules
docs/           Architecture, pricing model, scrapers, AI safety and operations
```

## Roadmap

- [x] Exact pricing engine with price history
- [x] Provider comparison and evidence-backed recommendations
- [x] Chat and invoice input, and reports in Persian and English
- [x] One-command installer and offline bundle
- [x] Read-only monitoring of all your servers from one installation
- [x] Server dashboard with real usage, wasted spend and renewal dates
- [x] Price change and renewal alerts by email and Bale
- [x] Shared, signed price catalog
- [x] Spend ledger: payments by month, a monthly cost estimate, and the gaps between them
- [x] Owners and budgets per team, with alerts before a budget runs out
- [x] The CPU model of each server, and the CPU time its host takes away
- [x] A public record of price changes
- [x] Prices from one signed price service, with a mirror in Iran, instead of every server reading the providers
- [ ] Suggestions that are tracked to done, with the saving measured
- [ ] A monthly report by email or Bale
- [ ] An exact catalog for ArvanCloud through its API
- [ ] An optional small agent for servers behind NAT
- [ ] Warn when a provider changes a plan's specs but keeps its name
- [ ] Check totals against real invoices, with help from users

## Documentation

- **How it works:** the app explains its own calculations at `/how-it-works`, in Persian and English
- [Installation](docs/installation.md)
- [Monitoring your servers](docs/servers.md)
- [Running a public demo](docs/demo.md)
- [Architecture](docs/architecture.md)
- [Pricing model](docs/pricing-model.md)
- [Provider scrapers](docs/provider-adapters.md)
- [Sarfeh's price service](docs/price-service.md) and [its API](docs/price-service-api.md)
- [AI safety](docs/ai-safety.md)
- [Operations and production](docs/runbook.md)
- [Releasing](docs/releasing.md)
- [Changelog](CHANGELOG.md)

## Contributing

Contributions are welcome, especially new provider scrapers and price corrections. Please read
[CONTRIBUTING.md](CONTRIBUTING.md) first, and report security problems as described in [SECURITY.md](SECURITY.md).

## License

[Apache License 2.0](LICENSE)

---

<div dir="rtl">

## فارسی

**صرفه** یک ابزار متن‌باز برای مدیریت هزینه زیرساخت است، مخصوص استارتاپ‌ها و تیم‌های کوچکی که از ارائه‌دهندگان ابری و VPS ایرانی استفاده می‌کنند.

آن را روی یک سرور نصب می‌کنید و سرورهای دیگر را از داشبورد اضافه می‌کنید، یا زیرساخت خود را با فرم، چت یا فاکتور وارد می‌کنید. پس از تأیید، هزینه دقیق، مقایسه ارائه‌دهندگان و پیشنهادهای صرفه‌جویی را همراه با منبع و تاریخ قیمت می‌بینید.

- همه قیمت‌ها و صرفه‌جویی‌ها با کد آزموده‌شده محاسبه می‌شوند و هوش مصنوعی هیچ عددی را محاسبه نمی‌کند.
- اگر قیمتی موجود نباشد، به‌جای حدس زدن، نبود آن را نشان می‌دهیم.
- دسترسی به سرورها فقط خواندنی است و کلید SSH فقط می‌تواند یک اسکریپت خواندنی را اجرا کند.
- پرداخت‌های هر ماه را از روی فاکتور، شارژ کیف پول یا یک فایل CSV ثبت می‌کنید و کنار هزینه‌ای می‌بینید که زیرساخت تأییدشده باید داشته باشد؛ اختلاف بیش از ۱۰٪ علامت می‌خورد.
- هر منبع، سرور و پرداخت می‌تواند مال یک تیم باشد؛ هزینه هر تیم را هر ماه می‌بینید و برای کل سازمان و هر تیم بودجه می‌گذارید و در ۸۰٪ و ۱۰۰٪ با ایمیل یا بله هشدار می‌گیرید.
- برنامه بدون سرویس خارجی هوش مصنوعی هم کار می‌کند.

قیمت سرورهای ابری ارائه‌دهندگان ایرانی را بدون نصب هم می‌توانید ببینید: [صفحه قیمت‌ها](https://pendarsolutions.ir/sarfeh/prices/) یک اندازه سرور را نزد همه ارائه‌دهندگان کنار هم می‌گذارد، روزی دو بار از صفحه رسمی هر کدام خوانده می‌شود و کنار هر قیمت منبع و تاریخ آن آمده است.

<p align="center"><img src="docs/images/prices-fa.png" alt="صفحه قیمت‌ها: ۲ هسته، ۴ گیگابایت حافظه و ۵۰ گیگابایت دیسک نزد هفت ارائه‌دهنده، از ارزان به گران، با منبع و تاریخ هر قیمت" width="900"></p>

<p align="center"><img src="docs/images/overview-fa.png" alt="نمای کلی به فارسی: هزینه ماهانه، صرفه‌جویی ممکن، هزینه به تفکیک ارائه‌دهنده و محیط، و سه پیشنهاد اول" width="900"></p>

برای شروع، بخش [Quick start](#quick-start) را دنبال کنید.

</div>
