# Provider adapters

Interface (`packages/provider_adapters/base.py`):

```python
class ProviderAdapter(Protocol):
    provider_id: str
    source_url: str
    scope: set[tuple[str, str | None]]   # (service_type, product_family) this adapter is authoritative for
    key_skus: set[str]                   # absence -> warning
    async def fetch_catalog(self) -> RawCatalog: ...
    def normalize_catalog(self, raw: RawCatalog) -> list[CatalogItem]: ...
    async def healthcheck(self) -> AdapterHealth: ...

class InventoryConnector(Protocol):      # reserved, post-MVP, read-only credentials only
    async def list_resources(self, credentials): ...
    async def get_billing_export(self, credentials, month): ...
```

Adapters never invent values: an unstated field stays `None`; an unrecognised page raises
`ParseError` (a failed sync), never an empty or zero price. Rows from adapters go through the same
`derive_attributes` normalization as the seed so seed and live rows compare like-for-like.

## Status (verified against the official pages on 2026-10-04)

| Provider | Adapter | Source | Status | Notes |
|---|---|---|---|---|
| ArvanCloud | `ArvanCloudAdapter` | /fa/pricing/all | **blocked** | Non-browser clients get a JS bot-challenge page. The adapter detects it and fails the sync visibly (`SourceBlockedError`). Seed snapshot (price date 1405-03-30 = 2026-06-20) stays active and ages via freshness warnings. Next: ArvanCloud API connector (documented API exists). |
| Liara | `LiaraAdapter` | /pricing/ | **live** | Parses PaaS / DBaaS / IaaS plans (sections found by heading), Persian digits, and the IaaS sentence for download/upload/IPv4. Since 2026-12-15 the plans are a table: columns are found by their header (monthly, hourly, RAM, vCPU, disk), and a missing column fails the read; the old card layout is still read. PaaS and DBaaS have service levels (Basic, Silver, Gold); the page as served shows Basic, so those rows are Basic's (`service_tier: basic`), and a page showing another level first fails the read. Silver's and Gold's prices are worked out in the browser and aren't read. Email, AI and WordPress plans are out of scope and skipped. Object storage (`OBJECT-20GB`) is not on this page — outside the adapter's scope, so sync leaves it untouched. Live = seed (0 changes). |
| Server.ir | `ServerIrAdapter` | /vps/iran/ | **live** | Parses `div.isotope-item` cards: SKU, vCore vs Core (+ "نوع سرور" class), RAM, disk, traffic text and notes, datacenter, monthly price from `data-price-values` (plain numbers, since 2026-12-06) or the older `data-price`, VAT kept separate. On 2026-12-16 the page listed 10 plans (36 before: the Asiatech, Pars Online and bigger Pardis plans left it); its dedicated-core page (/vps/cpu-optimized/) mixes Mashhad/Ahwaz and foreign plans and isn't read. **Live differs from seed**: IRFH5024/5048/8048/1001224 now meter download at 1,600 Toman/GB (seed: fair-use 50 GB/day) and IRFH80612 is delisted. A sync versions these; history keeps the seed values. |
| IranServer | `IranServerAdapter` | /vps/iran/ | **live** | Parses all five family tables (NGP general purpose, NHT high traffic, NMO memory, NCO CPU, NHP heavy processing; 21 plans as of 2026-11-28). Until then only NGP was read, which listed IranServer by dearer plans (issue #2). A plan of an unknown family fails the read. The seed holds the NGP rows of 2026-10-04; the other families arrive from the live read. |
| Chabokan | `ChabokanAdapter` | /products/cloudserver/ | **live** | Reads plan objects embedded in the page, Iranian plans only. Prices had moved up from the seed on 2026-10-31 (NCO-small40-MHD 1,691,006 → 1,758,475). Multi-month prices are stored as attributes, never applied. |
| ParsPack | `ParsPackAdapter` | /cloud-server | **live** | Reads the calculator table embedded in the page (a JSON script since 2026-11-29, a script constant before; both are read), from the Iranian datacenters that can be ordered. Its own script charges disk + RAM + CPU per day, which reproduces the page's total exactly. Iranian datacenters and Linux prices only. If datacenters ever differ in price, the sync fails rather than guess. |
| MobinHost | `MobinHostAdapter` | /economic-vps/, /iran-vds/ | **live** | Reads Iran plan cards from both pages and skips foreign cards. A price unit it doesn't recognise fails the sync. |
| HostIran | `HostIranAdapter` | /cloud-service/cloud/cloud-info (its price API, JSON, in Rial) | **blocked** | HostIran asked to be listed and gave us the API. It lists every location; the adapter reads the Iranian clusters sold at their listed price, 124 plans: the professional cluster in Beheshti (fast disks, the table HostIran sent, and NVMe), Mashhad and Ahwaz (NVMe), and the enterprise (fast and economy disks), economy and enterprise plus (NVMe) clusters of its `iran` package, which names no datacenter. Each plan's SKU names its cluster; each row carries the cluster, its disk class and, where the API's own tiers state it, the hardware generation (enterprise G9, economy G8). Left out: `payam` and `nsx-payam` (a 40% discount the prices may or may not include) and packages without plans. A cluster read before that goes missing fails the read. The endpoint answers non-browser clients with ArvanCloud's browser check, so a live read fails (`SourceBlockedError`) until HostIran exempts it; meanwhile a copy saved from a browser is applied with `refresh_prices.py --saved hostiran=FILE`. The API states no traffic, IPv4 or CPU terms; HostIran stated them in writing on 2026-11-29 and the adapter puts them on every row: download free (1,000 Toman/GB only under its abuse policy, `abuse_download_toman_per_gb`), upload free (`traffic_policy: unlimited`), the first IPv4 free (`ipv4_included: 1`), dedicated CPU. Each row carries `terms_stated_on`, and the price page says the terms are HostIran's written statement (`terms_by_provider`). |
| TrustHost | `TrustHostAdapter` | my.trusthost.co/feeds/server-prices.php (its price feed, JSON, in Toman) | **live** | TrustHost asked to be listed and published a feed read from its billing system (WHMCS), the same 25 plans as https://trusthost.co/server/ (each orderable in its Fanap and Respina datacenters in Tehran; general, compute, memory, storage). vCPUs are shared, and one public IPv4 comes with each plan at no cost (`ipv4_included`, priced as an included line, not assumed). Each plan includes a monthly quota of traffic entering the server; traffic leaving it is free, and beyond the quota the feed's per-GB rate applies (`overage_toman_per_gb`, priced by the engine; volume rates kept as an attribute, not applied). Prices exclude 10% VAT (`trusthost-vat`). A feed whose VAT or traffic terms differ, or with an unknown CPU type or IPv4 count, fails the read. Live = seed. |
| Aviato | `AviatoAdapter` | aviato.ir/api/v1/plans (its public plans API, JSON, in Rial, no key; documented at aviato.ir/api-docs/plans) | **live** | Aviato asked to be listed and gave us the API. Four cloud server plans, the same as https://aviato.ir/pricing (Starter, Growth, Scale, Enterprise); the API's RouterOS plan, a router image not on that page, is left out. Billing is hourly (monthly price / 730 h); the monthly price is compared, and the hourly and powered-off prices are kept as attributes (`hourly_price_toman`, `stopped_monthly_toman`), never applied. Each plan includes a monthly quota of traffic entering the server (direction `ingress`, in GiB, reset on the first of each Gregorian month, Tehran time); traffic leaving it has no volume charge (stated on the pricing page); beyond the quota the API's per-GiB rate applies (`overage_toman_per_gb`, priced by the engine). `ip_count` is the IPv4 addresses included (`ipv4_included`). Aviato stated the rest in writing on 2026-12-14 (`TERMS`, on every row with `terms_stated_on` and `terms_stated_topics`): its own datacenter in Kerman (`datacenter` "Aviato (Kerman)"), shared CPUs, SAS SSD or NVMe disks depending on the host, all in RAID (`disk_class` `ssd_or_nvme`; `storage_type` stays unset, as it is part of a row's identity), and VAT of 10% not charged to individual accounts unless the customer asks (`vat_percent_on_request`): no tax rule, and the price page says when VAT applies. A reply in another currency, with another traffic direction or unit, or a plan without its numbers fails the read. Live = seed. |
| Asiatech | `AsiatechAdapter` | cloud.ir/price-by-region/ (its tariff page, plain HTML, in Rial) | **live** | cloud.ir is Asiatech's cloud (its infrastructure is in Asiatech's datacenters, per its about page). The six VPS plans (AT-VPS-B1 to A2): RAM, cores, disk, one free IP (`ip_free_count`; the page lists IPv6 apart and doesn't write the IP's version, so no IPv4 count), 150 GB of base traffic a month (`included_quota`, direction and the price beyond it not stated). Prices exclude VAT, which Asiatech's terms (clause 11) add at the tax authority's rate without giving it: no tax is added, and the price page says the figure is before VAT (`vat_added_rate_not_stated` → condition `vat_rate_not_stated`). Left out: the cloud server packages on the same page (their traffic charge, 25,000 Rial, has no unit, and their IP's cost isn't stated), the MikroTik plan, the enterprise package and the demo. A box whose price isn't Rial a month, or that lacks one of its five figures, fails the read. Live = seed. |
| Mahan Cloud | `MahanCloudAdapter` | cloud.mahannet.ir/vps/iran/ (its price table, plain HTML, in Toman) | **live** | Eleven Iran VPS plans (SSD20-2-2-100 to SSD200-24-8-500, and GOLD). Columns are found by their header, and an unknown column, unit or currency fails the read. Each plan's monthly traffic amount is its quota (`included_quota`); the page doesn't say which direction it counts or what traffic beyond it costs, so the engine counts both directions and traffic past it is `PRICE_UNAVAILABLE`. The 3- and 6-month prices are kept as `term_prices_toman`, never applied. VAT, datacenter, IPv4 and shared or dedicated CPU aren't stated and stay unset (the FAQ says every server has a fixed IP: `fixed_ip_stated`). On 2026-12-16 the homepage's desktop slider showed SSD20-2-2-100 at 662,000; the price table and its 3- and 6-month prices say 622,000, so the table is the source. Its terms reserve its content, name and logo (clause 12); the price page shows its favicon beside its name to identify it, as with every provider. Live = seed. |
| Ferdowsi Cloud | `FerdowsiAdapter` | api.ferdowsi.cloud/api/v2/planning/mhd-fum1/flavors?type=DROPLET&public=True (the public plans API its price page reads, JSON, in Rial, no key) | **live** | The four ready cloud server plans of https://ferdowsi.cloud/fa/services-price (CI-1 2 cores / 4 GB / 25 GB to CI-6 8 / 16 / 100), in its only region with plans, mhd-fum1 at Ferdowsi University in Mashhad. The API is in Rial: the page shows its numbers divided by ten as Toman (CI-1: hourly 17,500 → "1,750 تومان/ ساعتی"), and the page's fee table agrees (disk 150 Rial per GB an hour = "هر ۱۰۰ گیگ ۱۵۰۰ تومان"). Billing is hourly; the API's monthly price is 720 hours of the hourly one, and a plan where it isn't fails the read. The monthly price is compared; the hourly one is kept (`hourly_price_toman`). Every card says one IP comes with the plan (`ipv4_included: 1`; the hourly price includes the API's IP rate). Traffic is "نامحدود منصفانه" (`traffic_policy: fair_use`) with no limit stated, so no `fair_use_download_gb_per_day`: quotes include traffic and say the limit is unstated. VAT, shared or dedicated CPU and disk class aren't stated (the API's `disk_type` says hdd, the cloud server page says NVMe) and stay unset. Left out: the API's VPS plans (three of the same sizes at the same prices, not on the price page), XPC (VIP) and custom sizes. A plan with VIP, gift or discount fields set, traffic other than unlimited, or a unit it doesn't know fails the read; a switch to Toman would move every price tenfold, which the sync holds. Its terms reserve its names and services; the price page shows the mark from its dashboard's logo beside its name to identify it, as with every provider. Live = seed. |
| PaastaCloud | `PaastaAdapter` | paasta.cloud/pricing (its pricing page; the plans, regions and disk rates are in the page's server-rendered data; robots.txt allows the page and disallows /api/) | **live** | A container platform (PaaS): apps run as containers, with no root and no IP of their own, so its rows are `paas` and never in the server comparison; the price page lists them in a tab of their own beside Liara's PaaS plans. Five app plans (Basic 250m CPU / 256 MiB to Ultra 4 cores / 8 GiB; CPU in thousandths of a core, memory MiB ÷ 1024 as GB), the same price in every region. Each plan's monthly (prepaid) price is compared; the hourly PAYG price and the 3/6/12-month prices (`term_prices_toman`; 12 months is ten months' price) are kept. Three parts of the page must agree: the calculator's data, each card's price widget (1-month and hourly prices) and each card's facts (CPU, memory, network speed, traffic alert). Traffic has no separate charge ("آستانهٔ ترافیک فقط برای هشدار مصرف است و هزینهٔ جداگانه ایجاد نمی‌کند": `traffic_charged: false`, threshold kept as `traffic_alert_gib`, None where a card says "ندارد"); each card states a network speed (`network_mbps`: 20 Mbps, Ultra 50). Persistent disk is bought apart: one `storage_component` / `app_disk` row per region and disk class, per GiB a month, with its minimum and maximum size (Tehran Neda 1: five classes, 30,000 to 40,000; Iran Samin 1: local disk, 20,000, up to 100 GiB; Europe Hetzner 1: 30,000). VAT, shared or dedicated CPU and disk hardware aren't stated and stay unset. A page without the calculator's data, a plan whose card or price widget is missing or disagrees, or a disk in a region the page doesn't list fails the read. Live = seed. |
| Sepehr Sabz | `SepehrSabzAdapter` | server.sepehrsabz.ir/store/vps-tic, /vps-asiatech, /vps-respina (its store's plan cards, plain HTML, in Rial) and each family's order form | **live** | Sepehr Sabz asked to be listed. Six VPS plans on each of three uplinks (TIC, Asiatech, Respina), 18 rows; the uplink is kept on the row (`uplink`), not shown as a service level. Each card: cores, RAM, disk, port, 50 GB of traffic (`included_quota`, direction not stated), a 30-day service period (`30_days`) and «شروع از … ریال ماهانه». Plans come with 10 or 20 GB of disk; more is bought on the order form's «فضای دیسک اضافه» slider, whose price is on no page. So in each family the reader opens the first plan's order form and posts it, as the page itself does, for its summary with 10 GB of extra disk: that gives the price a GB (`extra_disk_toman_per_gb`, 5,000 Toman on 2026-12-21; the slider's top is `extra_disk_max_gb`), the 10% VAT (tax rule `sepehrsabz-vat`), an IPv4 at no cost (`ipv4_included`) and the plan's price again, which must equal the card's. The slider has no unit written; it is read as GB, like the plan's disk. Shared resources (`cpu_shared`) and 910,000 Toman a terabyte for traffic beyond the 50 GB are what Sepehr Sabz wrote to us on 2026-12-21 (`terms_stated_on`); the terabyte price is kept (`extra_traffic_toman_per_tb`) and not applied. An unknown feature, a price not in Rial a month, a service period other than 30 days, a summary that disagrees with the card or a VAT rate other than 10% fails the read. sepehrsabz.ir itself answers only clients that keep the cookie its CDN sets; the store does not ask for one. Left out: the download VPS, the «ویژه» and GPU servers, dedicated servers, the Netherlands VPS. Live = seed. |
| Abrha | — | — | seed only (discovery) | Only a starting price is public. |

Fixtures: real pages saved on 2026-10-04 in `tests/fixtures/providers/*.html.gz`. CI never hits live
sites. Refresh a fixture by saving the page again and re-running `tests/providers`.

## Updating prices by hand

For a provider that can't be scraped, such as ArvanCloud, copy the prices from the official page into a file:

```json
{
  "provider_id": "arvancloud",
  "source_url": "https://www.arvancloud.ir/fa/pricing/all",
  "price_date": "2026-11-01",
  "prices": [
    {"sku": "IR-CPU-STANDARD", "price_toman": "250000"},
    {"sku": "IR-TRAFFIC-EXAMPLE", "tier_min": "1000", "price_toman": "900"}
  ]
}
```

Then run `python -m finops_api.cli price-import --provider arvancloud --file prices.json`. An unknown SKU fails the
whole file, rows it doesn't mention are kept, and a sharp price move is held for review like any other update.

Reviewed files are kept in [`data/price-files/`](../data/price-files), newest last, so every installation can apply
the same one. The public price table takes one with `python scripts/refresh_prices.py --import FILE` (see
[deploy/sarfeh-site](../deploy/sarfeh-site/README.md)). A file's rows are dated the day it is applied, and the price
page marks them old again 14 days later, so ArvanCloud needs reading again about twice a month.

## Sync pipeline

`run_provider_sync` (API `POST /api/v1/admin/providers/{id}/sync`, CLI `make sync-prices`, worker
twice daily at 03:15 and 15:15 Asia/Tehran):

1. fetch → 2. normalize → 3. `plan_sync` guardrails → 4. apply (close + insert versions) or hold.

| Guardrail | Result |
|---|---|
| fetch/parse error, bot challenge | `failed` (nothing applied, visible on Providers/Integrations) |
| zero items | `failed` |
| median \|price change\| > 25% across matched rows | `quarantined`: new rows stored in `pending_items`, admin approves via `POST /admin/sync-runs/{id}/approve` |
| key SKU missing | `warning` (row closed as `removed`) |
| source hash changed, parser output unchanged | `warning` |
| provider price date older than `stale_after_days` | `warning` |

Only rows inside an adapter's `scope` can be closed. Failures and quarantines are logged at ERROR as
structured JSON (`{"alert": "price_sync", ...}`) for the alerting stack.

## Adding an adapter

1. Save the official page as a gzipped fixture.
2. Implement `normalize_catalog` with `base_item(...)`; set `scope` and `key_skus`.
3. Assert in a test that parsed rows match the current seed rows (or document each difference).
4. Register in `provider_adapters/__init__.py: ADAPTERS`.
