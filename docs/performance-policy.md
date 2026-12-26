# Performance test policy

Sarfeh will test how fast servers really are, not only what they cost: CPU, disk, network inside and outside Iran,
and how steady each stays over a week. This page sets out the rules for those tests **before the first result is
published**, so providers and visitors can hold us to them.

> Results are on the [performance page](https://pendarsolutions.ir/sarfeh/performance/). Testing started on
> 2 December 2026 with one of Pendar's own ParsPack servers.

## The rules

1. **Results are never sold, edited or removed on request.** Paying Pendar for a listing, or for anything else, has
   no effect on whether, when or how a provider is tested, or on what is shown.
2. **We test as an ordinary customer.** Pendar orders the server itself through the provider's normal panel, at list
   price, and never tests a server a provider set up for it. A provider may give credit to pay for a test server;
   Pendar still orders the server itself, and the results say the credit came from the provider.
3. **Everything is published.** The test script and its version, every raw result, the dates, and the exact plan
   tested, so anyone can check the work or run the same test themselves.
4. **One server, one week, said plainly.** A result describes the server we rented in the week we tested it. Another
   server of the same plan may sit on a quieter or a busier host, so each round is repeated and the history kept.
5. **A provider may answer.** If a provider sends a reply to its results, it is linked beside them, unedited.
6. **A provider may ask for a retest,** once per round, with a reason. Pendar decides, and if a retest is done, both
   results stay up.
7. **Old results are dated, never quietly dropped.** A result older than six months is marked as old, and is
   replaced by a new round.
8. **Results people send in are kept apart.** Anyone will be able to run the same test on their own server and send
   the result. Those results are shown separately from Pendar's, never mixed into the same figure, and one far from
   Pendar's for the same plan is checked before it is shown.
9. **Test servers are used for nothing else,** and are deleted when the week ends.

## How a server is tested

The same script runs every test the same way on every server, **every three hours for seven days**, so busy evenings
and quiet nights are both in, with a light check of the network, DNS and developer services every ten minutes in
between.

| What is measured | Why it matters |
|---|---|
| **CPU speed**, on one core and on all cores | How fast a single request is served, and how much work the server does at once |
| **CPU steadiness**: the slowest second of the all-cores test, against a usual one | A speed that drops in the middle of the work shows, where an average would hide it |
| **CPU taken by the host** (steal) | The clearest sign of an oversold host: time your server waited while another customer used the CPU |
| **Encryption**, on one core: encrypting data, and signing new connections | What every HTTPS site does; newer CPUs do it several times faster |
| **Disk speed**, small random reads and writes, and large sequential ones | Small random ones are what a database does all day; sequential ones are backups and large files |
| **Confirmed writes, slowest 1%** | What a database waits for on every save. A good average can hide very slow moments |
| **A database-like disk mix**: 70% random reads and 30% random writes at once | Closer to a busy database than reads or writes alone |
| **Latency inside Iran**, to TCI, Shatel, Shecan, Electro, Aparat, Digikala and Snapp | How quickly users on the main Iranian networks reach the server |
| **Latency outside Iran**, to Cloudflare and Google | How far the server is from the rest of the internet |
| **DNS speed**, of the DNS the provider gave the server: for a popular name and for a new one | Every connection to a new name waits for it first |
| **Reaching developer services**: GitHub, Docker Hub, PyPI, npm, Go modules, Google, the Ubuntu archive, Let's Encrypt and Hugging Face | Whether installs and deployments work from the server, or a service refuses it (as with sanctions), or it is filtered |
| **Download speed**, from two Iranian sources and one outside Iran | Each source is shown on its own: a provider's own mirror is naturally fast from its own servers |
| **Upload speed**, to Cloudflare (outside Iran) | Backups and serving users mean sending data out |

Each figure is shown as the typical value of the week **and its bad end**, so a server that is fast but
unreliable shows both. A failed download counts as no speed, and an unanswered ping as lost.

## What the results don't measure

Support, uptime over months, the control panel, backups and billing matter too, and aren't measured here. The
ranking is of the servers tested, not of everything their providers sell: it shows what one plan delivered, so you can
weigh it against its price.

## How the score is worked out

Each server gets a score out of 100, and the performance page lists the servers by it. The code is
[`scripts/performance_score.py`](../scripts/performance_score.py).

- In each measure the best server on the page gets 100, and each halving of speed (or doubling of time) takes 20
  points. The typical value counts for 70% and the bad end of the week for 30%.
- All-cores CPU speed is compared per core, because the servers aren't the same size. Times under 1 ms count as equal.
  Each percentage point of CPU the host takes costs 10 points. Developer services score the share of checks that worked.
- A section's score is the average of its measures. The total is their weighted average: disk 25%, CPU 20%, latency
  inside Iran 10%, developer services 10%, and 5% each for CPU taken by the host, memory, encryption, latency outside
  Iran, DNS, download and upload. A section that couldn't be measured is left out and the others share its weight.
- The total is a whole number, and equal totals share a place. A few points' difference means little.
- A server gets a place after a full week of tests; until then its score is shown without one. An app on a container
  platform isn't a server, so it never gets a place.
- Price isn't part of the score. A score can change when another server is added, since the best may change.

## Questions and replies

Providers and readers can write to Pendar about a result through
[GitHub issues](https://github.com/pendarsolutions/Sarfeh/issues). Changes to this policy are dated here.

- **2 December 2026:** rule 2 now covers credit a provider gives to pay for a test server.
- **14 December 2026:** six more measures: CPU steadiness, encryption, a database-like disk mix, DNS speed, reaching
  developer services and upload speed.
- **24 December 2026:** servers get a score, and the page lists them by it.
