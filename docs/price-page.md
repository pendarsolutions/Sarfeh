# Reading the price page

The [price page](https://pendarsolutions.ir/sarfeh/prices/) shows one server size at every Iranian cloud provider
Sarfeh reads, cheapest first. Every price was read from the provider's own source, and links to it with the date it
was read. The page compares prices and published specs, not network quality, support or uptime.

## Pick a size

Choose the vCPUs, the memory and the disk. The grid has 1, 2, 4, 8 and 16 vCPUs, three memory sizes for each (for
example 2, 4 or 8 GB with 2 vCPUs), and 25, 50, 100, 200 or 400 GB of disk.

For each provider the page shows **its cheapest option that covers the size**. A provider that sells no plan exactly
that size shows the next one up, marked **Bigger than asked**, with its own vCPUs, memory and disk on the card.

Every size is priced the same way: one public IPv4 and no traffic. Traffic terms differ too much between providers to
fold into one number, so each card states its own terms instead.

The address keeps the size (`?cpu=2&ram=4&disk=50`), so a comparison can be shared as a link. Add `&lang=en` for the
English page.

## The order

Cards run from the cheapest to the dearest monthly price, in Toman. The first is marked **Cheapest**, and every other
card says how many times the cheapest it costs, for example "2.4 times the cheapest".

Prices are as the provider published them, before VAT. Where a provider says it adds VAT, the card shows it on its own
line ("plus 73,728 Toman VAT"). Nothing is estimated: a provider whose price for the size can't be worked out exactly
isn't ranked (see [Not in this comparison](#not-in-this-comparison)).

## What a card says

| Part | What it means |
| --- | --- |
| Plan | The provider's own plan name. Two providers price differently: **Priced from components** (ArvanCloud, per vCPU, GB of memory and GB of disk, in the class named) and **Priced by size** (ParsPack, whose calculator prices any size by the day) |
| Specs | vCPUs, memory, disk, and the disk type where the provider states it (SSD, NVMe, HDD, or hybrid HDD + SSD) |
| CPU | **Shared CPU**, **Dedicated CPU**, or "not stated" when the provider doesn't say |
| Traffic | The plan's traffic terms: a monthly quota ("1,000 GB of traffic a month"), a quota of incoming traffic with outgoing free, unlimited, unlimited at a limited speed, unlimited with fair use, billed separately, or "traffic terms aren't published" |
| Datacenter | Where the provider names one |
| Service level | The provider's own name for the cluster the plan runs on, and the hardware generation where the provider states it (for example HostIran's "کلاستر اقتصادی · G8") |
| CPU model | A model a user reported from a server on that plan, with the date. [Report yours](https://github.com/pendarsolutions/Sarfeh/issues/new?template=cpu-model.md) |

Below that, a card lists what the figure assumes or leaves out:

| Line | Meaning |
| --- | --- |
| One IPv4 is assumed to come with the plan | The provider doesn't say whether an address is included; one is assumed |
| One IPv4 included with the plan at no cost | The provider says so |
| Includes … Toman for one IPv4 | The address costs extra, and the figure includes it |
| Priced without traffic | The provider hasn't published its traffic terms, so the figure is the plan alone |
| Download and upload are free; only if the provider finds abuse … | Free traffic, with a per-GB price for abuse |
| The price is for 30 days, not a calendar month | The provider sells 30-day periods |
| The price list mentions a setup fee | A one-time fee that isn't in the monthly figure |
| Terms as the provider stated them in writing (date) | Terms that aren't in the provider's public source, but that it stated to Sarfeh in writing |
| Prices and terms as the provider submitted them to Sarfeh (date) | The provider [submitted its prices itself](./submitting-prices.md) |

### The source line and old prices

The bottom of each card names the price's source (a link to the provider's page) and the day it was read. A price
read more than **14 days** ago is marked **Old price**: it may have changed since.

## Not in this comparison

Under the cards, the page lists providers that aren't ranked for the size, and why:

- **It publishes starting prices only** (Abrha), so there is no exact price to compare.
- **It sells no plan that covers this size**, or the plan can't be priced exactly.

## The price changes tab

The second tab, [Price changes](https://pendarsolutions.ir/sarfeh/prices/?view=changes), records what each read found
changed, newest first. It can be filtered by provider. Each entry shows:

- which provider, when, and a summary: how many prices went up or down, and by about how much for most of them;
- a table of the plans or rates that changed, before and after, with the percentage; changed specs (vCPU, memory, disk,
  traffic) are listed too;
- plans **now on the page** (a plan the provider launched, or one Sarfeh just started reading) and plans **removed**;
- what came before: "Previous change: date, n days before", or for a provider's first recorded change, since when the
  old prices had been on record;
- the price date the provider itself puts on its prices, where it gives one;
- how the prices were read, where it wasn't automatic: **read by hand from the provider's official source**, or
  **submitted by the provider**;
- **New on the page** for a provider that has just joined, with its plans.

## The open data

Both tables behind the page are open, and readable from any site (they're served with
`Access-Control-Allow-Origin: *`):

- [prices.json](https://pendarsolutions.ir/sarfeh/prices.json): every size at every provider, as the page shows it;
- [changes.json](https://pendarsolutions.ir/sarfeh/changes.json): the record of changes.

The catalog the readers start from, with every provider's rows and the rules the prices are worked out with, is in
the repository, in [data/seeds](https://github.com/pendarsolutions/Sarfeh/tree/main/data/seeds).

## How the prices are read

- Each provider is read from **its own public source** (its price page, calculator or price feed) twice a day, at
  03:15 and 15:15 Tehran time, by the same readers a self-hosted installation uses
  ([scripts/refresh_prices.py](https://github.com/pendarsolutions/Sarfeh/blob/main/scripts/refresh_prices.py)).
- A read that fails keeps the provider's last good prices, with the date they were read, so a broken page never
  brings back older prices or empties the table.
- If prices move more than **25%** at once, nothing is applied until someone checks the move by hand.
- **ArvanCloud** and **HostIran** block automated reading, so their prices are read by hand from a browser; their
  entries say so on the changes tab.
- Providers can also [submit their prices](./submitting-prices.md); those are reviewed before they appear.

The same readers feed [Sarfeh's price service](./price-service.md), which self-hosted installations update from.

## Spotted a wrong price?

[Open an issue](https://github.com/pendarsolutions/Sarfeh/issues/new?template=wrong-price.md) with the provider, the
plan, the price the page shows, the price on the provider's own page with a link, and the date you checked. Issue
[#2](https://github.com/pendarsolutions/Sarfeh/issues/2) is an example: it showed that only IranServer's dearer plans
were being read, and led to the fix.
