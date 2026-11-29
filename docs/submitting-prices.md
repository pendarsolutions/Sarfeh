# Submitting your prices (for providers)

If you sell cloud servers in Iran, you can put your plans on Sarfeh's
[price page](https://pendarsolutions.ir/sarfeh/prices/) yourself, at
[pendarsolutions.ir/sarfeh/submit](https://pendarsolutions.ir/sarfeh/submit/). You fill in one form and one
spreadsheet; we review the request, and once it's approved your plans appear on the page with you as their source.

The page has four parts.

## 1. Company and contact

- Your company's name in Persian and in English, and its website.
- Your name, a work email (preferably on your company's domain) and, if you like, a phone number.

Contact details are only used to review this request. They aren't shown on the price page.

## 2. Terms

These hold for every plan in your file, so they're asked once.

**CPU**: shared, dedicated, or "we don't say". The price page shows it on each card.

**Traffic**: how your plans' traffic is billed. Choose this before you add the file: the file is checked against it.

| Choice | What the file's traffic column means |
| --- | --- |
| Unlimited and free | Nothing; you can leave the column empty |
| A monthly quota of outgoing traffic (download) | Each plan's monthly quota of traffic leaving the server |
| A monthly quota of incoming traffic (upload); outgoing is free | Each plan's monthly quota of traffic entering the server |
| A monthly quota for incoming and outgoing together | Each plan's monthly quota, with both directions counted |

With a quota, you can also give the **price per GB beyond the quota** (in Toman). Leave it empty if you don't sell
extra traffic at a fixed price.

**IPv4**: how many public IPv4 addresses come free with each plan (0 or more), and optionally the monthly price of
one more.

**VAT**: whether your prices already include 10% VAT, or VAT is added on top. When it's added, the price page shows
it on its own line, as it does for other providers.

## 3. The price file

Download the template (Excel) from the page and fill in one row per plan. Keep the headers; their order doesn't
matter.

| Column | Required | Example |
| --- | --- | --- |
| Plan name | yes, each name once | `Cloud-2` |
| vCPU | yes | `2` |
| RAM (GB) | yes | `4` |
| Disk (GB) | yes | `50` |
| Disk type | no: SSD, NVMe or HDD | `NVMe` |
| Monthly price (Toman) | yes, a whole number | `1200000` |
| Monthly traffic (GB) | when traffic is a quota | `1000` |
| Datacenter | no | `تهران` |
| Order link | no: the page where this plan is bought | `https://example.ir/order/cloud-2` |

- Numbers can be written with Persian or English digits, with or without thousands separators.
- Prices are monthly, in Toman. A price that looks too low for a month gets a note, in case it was written in
  thousands of Toman.
- The file can be `.xlsx` or a UTF-8 `.csv`, up to 60 KB and 300 plans. A template with 300 plans is about 20 KB.

When you choose the file, the page checks it at once and shows your plans as a table. If something is wrong, for
example a price left empty or a plan name used twice, every problem is listed with its row number, so you can fix
them all and choose the file again.

## 4. Send

Add a note for the reviewer if you want, and press **Send for review**. The page shows a request number. If email is
set up for the page, you get a link to confirm your address first.

## What happens next

- **We review the request.** Once it's approved, your plans are on the price page at once. Self-hosted
  installations of Sarfeh get them through the price service; a provider new to Sarfeh reaches them with the next
  release.
- **Each card says where the prices come from**: "Prices and terms as the provider submitted them to Sarfeh", with
  the date. The card's source link is the plan's order link, or your website.
- **The page is ordered by price only.** Submitting doesn't move anyone up or down.
- **Prices are marked old after 14 days.** Send the file again whenever your prices change, or to keep them current.
  Sending it again replaces your plans on the page: plans missing from the new file are removed, and the change shows
  on the [price changes tab](./price-page.md#the-price-changes-tab).
- **Already on the page?** Providers whose prices are read automatically from their own site don't need to submit.
  If one does, its next automatic read replaces the submitted plans. If a price on the page doesn't match what you
  sell, [tell us](https://github.com/pendarsolutions/Sarfeh/issues/new?template=wrong-price.md).

For how the service behind the page works (storage, review, the API), see
[Provider price submissions](./provider-submissions.md).
