# Customers' experiences of a provider

The price page has a tab, **Customer experiences** (`/prices/?view=experiences`, and `&provider=liara` for one
provider), where a customer of a listed provider writes what it has been like: what they run there, for how long,
three marks out of five (stability, support, no billing surprises) and up to 400 characters. Every offer on the price
list links to its provider's experiences.

Sarfeh cannot check that a writer really is a customer, and the page says so. That is why nothing a visitor sends is
shown before the owner has read it.

## What a visitor sends, and what happens to it

1. The form posts to the submit service (`POST /experiences`; `apps/submit/finops_submit/experience.py`). No account,
   email or phone number is asked for.
2. The service keeps it as **waiting** in `experiences.db`, beside the reader's state, with what the filter found in
   it, and sends the owner a Telegram message with a link to it (if `admin-notify.json` is set up; see
   [Price submissions](provider-submissions.md)).
3. On the admin page (`/admin/`, above the price submissions) the owner shows it, turns it down, or later takes it
   off the page again.
4. Each decision rewrites `experiences.json` on the site, which the price page reads as it reads `prices.json`. It
   holds only what was approved: name as written, month, the three marks, the text, and the provider's answer.

A provider's averages are shown from three experiences on: one note is not an average.

## The filter

The filter (`textcheck.py`) refuses nothing. It tells the owner where to look:

| Flag | Raised by |
| --- | --- |
| Listed word | an insult or swear word, in Persian, in Persian written with Latin letters, or in English |
| Accusation | a claim that the company cheats (fraud, theft, lying): possibly true, and the owner's call |
| Link | a web address or a Telegram link |
| Contact detail | a phone number, an email address or an @handle |

Before matching, the text is flattened: Arabic forms of Persian letters, half-spaces, vowel marks, stretched or
repeated letters and words spelled out letter by letter all come down to the same string.

To add words without a release, put them one a line in `experience-words.txt` in the state folder (`#` starts a
comment). The service reads the file on every experience.

## What keeps it honest

- **One address, one experience per provider in 30 days.** A visitor's address is never stored: only a keyed hash
  of it (the key is `experience-key` in the state folder, made once). The admin page shows when several experiences
  came from the same address.
- **Five experiences an hour per address**, and a hidden field that only a robot fills in.
- **A form posted from another site is refused.**

## A provider's answer

Under every published experience is a link, "The provider? Answer this". The answer is sent with a name and a
company email (never shown), waits for the owner like the experience did, and the admin page says whether the email
is at the provider's own website's domain. The owner can also type an answer in directly, or remove one.

Sarfeh does not confirm the email by sending a link: an answer is shown because the owner judged it to come from the
provider.
