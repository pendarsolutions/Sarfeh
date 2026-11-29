# Provider price submissions

A provider can put its prices on the price page without a pull request or an email: it fills a spreadsheet on
`/sarfeh/submit/`, confirms its email address, and the request waits on the owner's page, `/sarfeh/admin/`. One click
there puts the plans on the price page and sends them to both price-service mirrors.

```
provider                     submit service (sarfeh-submit)                 owner
/sarfeh/submit/  --upload--> POST /api/preview     (checks, shows the table)
                 --send----> POST /api/submissions (stored; email to confirm)
email link ----------------> GET  /api/verify      (pending)
                                                    <-- GET  /api/admin/...   /sarfeh/admin/
                                                    <-- POST /api/admin/submissions/{id}/approve
                             writes the plans into the reader's state (state/prices-state.json), rebuilds
                             prices.json and changes.json, signs the catalog and sends it to the mirrors
```

## Where things live

- Service: `apps/submit/finops_submit/` (FastAPI), run as the container `sarfeh-submit` beside `sarfeh-site`
  (`deploy/sarfeh-site/compose.yml`). It mounts the reader's checkout (`~/sarfeh/src`, read only), its state
  (`~/sarfeh/state`) and the site's files (`~/sarfeh/www`).
- Requests: `state/submissions.db` (SQLite) and each uploaded file in `state/submissions/`.
- Approved plans: in the reader's state like any read, under `providers.<id>` with `"source": "submission"`; a provider
  that isn't in the seed also gets `submitted_providers.<id>` (its name, website, engine policy and VAT rule), which
  `scripts/refresh_prices.py` merges into the catalog. The twice-daily read leaves them alone: no adapter reads them.
  A provider that *is* read automatically (it has an adapter) can still be approved, but its next successful read
  replaces the submitted plans; the admin page says so.
- Both writers of the state (the timer's `refresh_prices.py` and the service) take `state/prices.lock` first.
- Pages: `site/submit/` and `site/admin/` (React, like the rest of the site).

## Settings (files in `~/sarfeh/state/`, none in the repo)

| File | What | Without it |
| --- | --- | --- |
| `admin-secret` | a random string; nginx adds it as `X-Sarfeh-Admin` to `/api/admin/` requests after the password check, and the service refuses admin requests without it (other projects' containers share the Docker network) | admin API refuses everything |
| `smtp.json` | `{"host", "port", "username", "password", "from", "security": "ssl" or "starttls"}` | no emails: a request goes to the admin page unconfirmed, marked so; a rejection note isn't sent |
| `admin-notify.json` | `{"telegram": {"token", "chat_id"}}`: a message to the owner when a request is confirmed | no message |

Telegram is set up with `deploy/sarfeh-site/admin-telegram.sh`, run on the server: it asks for the token and chat id,
sends a test message and writes the file.

The admin page uses the same password as the visit counts beside it at `/sarfeh/admin/visits/` (`stats-auth/htpasswd`); one sign-in covers both.

## The spreadsheet

`GET /api/template.xlsx`. One row per plan; headers in Persian and English, found by their words, not position:

| Column | Required | Example |
| --- | --- | --- |
| Plan name (`نام پلن`) | yes, unique | `Cloud-2` |
| vCPU (`هسته`) | yes, > 0 | `2` |
| RAM, GB (`حافظه`) | yes, > 0 | `4` |
| Disk, GB (`دیسک`) | yes, > 0 | `50` |
| Disk type (`نوع دیسک`) | no: SSD, NVMe, HDD | `NVMe` |
| Monthly price, Toman (`قیمت ماهانه`) | yes, a whole number > 0 | `1200000` |
| Monthly traffic, GB (`ترافیک`) | when traffic is a quota | `1000` |
| Datacenter (`دیتاسنتر`) | no | `تهران - آسیاتک` |
| Order link (`لینک سفارش`) | no, http(s) | `https://example.ir/order/2` |

`.xlsx` or `.csv` (UTF-8), up to 60 KB (a template with 300 plans is about 20 KB; the edge proxy refuses
bodies over 64 KB on this domain) and 300 plans. Persian digits and thousands separators are accepted.

## API

Base: `/sarfeh/api` (the service's `root_path`). Errors carry both languages:
`{"message_fa": "...", "message_en": "..."}`.

### Public

`GET /template.xlsx` – the template.

`POST /preview` – multipart: `file`, `traffic_mode` (as in `terms` below). Nothing is stored.

```json
{
  "plans": [{"row": 2, "name": "Cloud-2", "vcpu": "2", "ram_gb": "4", "disk_gb": "50", "disk_type": "nvme",
             "monthly_toman": "1200000", "traffic_gb": "1000", "datacenter": null, "order_url": null}],
  "errors": [{"row": 3, "column": "monthly_toman", "message_fa": "...", "message_en": "..."}],
  "warnings": [{"row": null, "column": null, "message_fa": "...", "message_en": "..."}]
}
```

`row` is the spreadsheet's row number (the header is row 1). A file it can't read at all: 400
`{"detail": {"message_fa", "message_en"}}`; too big: 413; too many requests: 429.

`POST /submissions` – multipart: `file` and `data`, a JSON string:

```json
{
  "company": {"name_fa": "هاست نمونه", "name_en": "Example Host", "website": "https://example.ir"},
  "contact": {"name": "...", "email": "sales@example.ir", "phone": "021..."},
  "terms": {
    "cpu": "shared | dedicated | not_stated",
    "traffic_mode": "unlimited | quota_download | quota_upload | quota_total",
    "overage_toman_per_gb": "1000 or null",
    "ipv4_included": 1,
    "ipv4_extra_toman": "250000 or null",
    "vat_included": false
  },
  "note": "anything for the reviewer"
}
```

`traffic_mode`: `unlimited` (traffic free, the traffic column may stay empty); `quota_download` (the column is a
monthly quota of traffic leaving the server); `quota_upload` (a quota of traffic entering it; leaving is free);
`quota_total` (both directions count). `overage_toman_per_gb`: the price beyond a quota, if any. `ipv4_included`: how
many public IPv4 come with a plan (0 or more); `ipv4_extra_toman`: the monthly price of one more. `vat_included`:
whether the prices already include 10% VAT.

201 `{"id": "k3v9x2...", "status": "unverified" | "pending", "email_sent": true}`: `pending` straight away when email
isn't set up. 422 `{"detail": {"errors": [{"field": "contact.email", "message_fa", "message_en"}]}}`, or with the
spreadsheet's errors (`row`, `column`) when the file has any.

`GET /verify?token=...` – confirms the address: 303 to `/sarfeh/submit/?verified=1` (or `?verified=0` for a link
that's wrong, used or more than two days old).

### Admin (behind the password; JSON; a POST must be `Content-Type: application/json`)

`GET /admin/status` – `{"email_configured": bool, "providers": [{"id", "name_fa", "name_en",
"read_automatically": bool}]}`.

`GET /admin/submissions` – newest first:

```json
{"submissions": [{"id": "...", "status": "pending", "created_at": "2026-11-29T09:12:00+00:00",
                  "verified_at": "...", "decided_at": null, "company": {...}, "contact": {...},
                  "plans_count": 12, "provider_id": "examplehost", "provider_exists": false}]}
```

`provider_id` is the one suggested from the website (`example.ir` -> `example`), or the one it was approved under.

`GET /admin/submissions/{id}[?provider_id=x]` – everything above plus `terms`, `note`, `admin_note`, `plans` (as in
the preview), `file_name`, `result` (after a decision), and `diff` against the plans on the page now for that
provider id:

```json
{"provider_id": "hostiran", "exists": true, "read_automatically": true, "unchanged": 3,
 "new": ["Cloud-9"], "removed": ["Old-1"],
 "changed": [{"name": "Cloud-2", "old_toman": "1100000", "new_toman": "1200000", "percent": "9.1"}]}
```

`POST /admin/submissions/{id}/approve` – `{"provider_id": "examplehost"}` (lowercase letters and digits). Puts the plans
on the price page and publishes: 200 `{"status": "approved", "provider_id", "plans": 12, "event": {"new": 12,
"changed": 0, "removed": 0} | null, "published": ["price service: sending in the background; ..."]}`: the page's files
are rewritten before it answers; the catalog goes to the mirrors in the background (the edge proxy gives a request 30
seconds, and every scheduled read sends it again anyway). 409 if it was already decided. 400 with a message if it
can't be applied.

`POST /admin/submissions/{id}/reject` – `{"note": "why"}`: 200 `{"status": "rejected", "email_sent": bool}`.

## On the price page

A submitted plan is a fixed-price plan (`fixed_sku`) with the provider's terms on it, and its card says the prices and
terms are the provider's own submission, with the date (`submitted_by_provider`). The change tab marks the event
"submitted by the provider". Rows count as old 14 days after the submission, like any read.
