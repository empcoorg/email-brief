# email-brief

A template for an **automated, personalized email briefing**, run entirely by a [Claude](https://claude.ai) Routine with your own email connector(s) — Gmail, Outlook, or any other email connector available to your Claude account. Supports summarizing single or multiple email accounts, sent as a single report to your email address of choice. On your schedule (daily, Mon-Wed-Fri, weekly — any cadence, time and timezone) it reads everything since the previous run, researches markets/crypto/AI news on the web, and delivers one designed brief two ways: a themed standalone HTML file in the Claude session, and a phone-friendly HTML email to an address you choose.

No servers, no API keys, no code to deploy. Each run is a fresh Claude session with your email connector attached: it reads your mail, gathers the facts, and renders the brief with this repo's own generator — so the layout is tested code, not a design re-interpreted from prose every morning.

**Contents**
- **Setup** — [Quick start](#quick-start--ask-claude-to-set-it-up-for-you) · [Manual Setup](#manual-setup) · [Developer notes](#developer-notes)
- **What you get** — [What it looks like](#what-it-looks-like) · [What a brief contains](#what-a-brief-contains) · [What's in this repo](#whats-in-this-repo)
- **Design** — [Themes](#themes) · [Design principles](#design-principles-the-template-encodes)
- **Privacy** — [Data policy](#data-policy--no-personal-content-in-this-repo)

## What it looks like

All content below is **mock data** for a fictional "Alex Sample" — nothing real. Screenshots show the standalone HTML file in dark mode (it follows your system theme — see [Themes](#themes)). Masthead and the "needs you today" action bar:

![Mock brief — masthead and action bar](docs/mock-brief-top.png)

Section 2, Relevant job posts — application-status lead-ins, the ranked-leads table with bordered fit badges (STRONG FIT / RELATED) and the color-code legend:

Section 1, high priority — what the window turned up, ranked by severity, each row striped in its own colour and carrying up to three tiers of detail:

![Mock brief — high priority section](docs/mock-brief-hipri.png)

![Mock brief — relevant job posts section](docs/mock-brief-jobs.png)

Section 3, Deposits & finances — summary tiles, and the money-movements table: bars diverge from a centered zero on one **USD** axis with even round breaks, so a foreign-currency charge is plotted at its converted value rather than its face number. External money stays separate from internal transfers.

![Mock brief — deposits and finances section](docs/mock-brief-sections.png)

Upcoming travel — section 2, directly under High priority, whenever a flight is booked and ahead; otherwise in its standing place after finances. Flights with their airport-local times, the airline flying each leg, per-leg confirmation codes, terminals, each flight's recent on-time record and where the booking stands (a coloured chip on the leg: confirmed, changed, unconfirmed, cancelled), then stays and other bookings: dates first with the check-in or door times under them, and where each was booked. Every booking is carried forward until its own date passes, whether or not new mail about it arrived:

![Mock brief — upcoming travel: flights, hotel, rail and event bookings](docs/mock-brief-travel.png)

The USPS digest — only the intended recipient's mail is detailed, with the full mailpiece scan rendered (downsampled but readable); other named recipients and generic addressees ("Current Resident", "Homeowner") appear only as counts:

![Mock brief — USPS Informed Delivery section with full mailpiece scan](docs/mock-brief-usps.png)

Package tracking — carrier, tracking number (or the link/order reference to query when the email has no number), sender, recipient, status and estimated arrival:

![Mock brief — package tracking section](docs/mock-brief-packages.png)

The researched cards. Section 8, the US market — indexes, your fund tickers and the large caps you list. Each row names its figure, the time it was taken and the currency it is quoted in, draws the session as a small red/green trend, and carries **1D**, **1W** and **YTD** columns on their own even axes, the direction arrow sitting on the zero its bar grows from:

![Mock brief — US market section: indexes, funds and large caps](docs/mock-brief-usmarket.png)

**The trend column is interactive on the page.** It is drawn from an intraday series the run collects (the payload's `SPARKS`), scaled to that row alone, with a dashed rule at the value it opened from. Hover anywhere along it and a rule marks that moment and prints what the figure was worth — below, mid-session, 6,338.17 on a line that opened at 6,336.30 and stood at 6,412.30 when the brief was built:

![Mock brief — hovering a trend line prints the value at that moment](docs/mock-brief-trend.png)

That is the whole of the page's interactivity, and the only script in the file; with scripting off it is the same drawing, minus the readout. The email cannot draw at all — the mail path strips images and SVG — so there the same shape arrives as block characters: `▁▃▅▄▇█`.

Section 9, cryptocurrency, follows the market directly, on rolling 24-hour and 7-day windows because a coin has no daily close:

![Mock brief — cryptocurrency section](docs/mock-brief-crypto.png)

Then the Fed & labor market, AI & programming and research & publications cards, which share the same grid:

![Mock brief — Fed & labor market, AI & programming and research & publications](docs/mock-brief-research.png)

> **Maintenance rule:** these screenshots are generated from [`sample_payload.json`](sample_payload.json) by [`docs/render_screenshots.py`](docs/render_screenshots.py). Whenever a PR changes anything the brief renders, regenerate them (`python3 docs/render_screenshots.py`; captures in dark mode) and commit the updated PNGs. **This is enforced, not a convention:** the script records a fingerprint of the rendered HTML in `docs/screenshots.lock`, and a test fails CI if the current render no longer matches it — so a UI change cannot merge while the README still shows the old one. It fingerprints the HTML rather than the pixels because font rasterisation differs between macOS and the Linux CI runner.
>
> **Aesthetics are pinned.** Every color and font lives in [`brief/theme.py`](brief/theme.py), and no renderer may hardcode one (a test enforces that). PRs must not alter any visual element unless the change is explicitly a requested design change — and the regenerated screenshots double as a visual-regression check: an unexpected visual diff in them means the PR touched aesthetics it shouldn't have. The test suite enforces the pin mechanically: `tests/test_email_brief.py` asserts the exact color tokens, fonts and theme mechanics, so an aesthetic drift fails CI before it ships.

## Quick start — ask Claude to set it up for you

Connect your email connector(s) in Claude (Settings → Connectors), then paste this to Claude:

> Read the template at https://raw.githubusercontent.com/empcoorg/email-brief/main/ROUTINE_PROMPT.template.md and set up the email brief for me. Walk me through every `{{PLACEHOLDER}}` in its table one at a time, and for each OPTIONAL section ask whether I want it before filling it in — drop the whole block if I don't. Cover all of them: which mailboxes to read and where to deliver the brief; which connector the brief is sent from; my timezone, cadence and run time; job-hunting keywords; whether I want the US market section, and then — either way — which international markets or exchanges to add; which cryptocurrencies to follow, if any; the funds and the individual stocks I want in the market tables, and the currency each table is quoted in; which of those rows should carry a trend drawing; whether to track what AI services bill me this year, and any opening balance they should start from; whether I want the VoIP, USPS Informed Delivery, package-tracking and retail-sales sections, and the details each needs; my scientific journals for the new-publications section; whether I want an evening update as a second Routine, and at what time. Tell me what each answer changes in the brief, and say which sections you dropped. Then create the scheduled Routine with the filled-in prompt (fresh session per run, my email connector(s) attached, the `Artifact` tool allowed so it can publish the full-brief page), tell me to add the domains in `docs/egress-allowlist-core.txt` to the Routine's network allowlist and why, and fire one test run so I can check the delivered email.

That's the whole setup. The rest of this README explains what you get and how to do the same steps by hand.

## What a brief contains

- **A "needs you today" action bar** — severity-striped items ranked by urgency.
- **Standing sections, numbered in this order:** high priority (first, so it sits directly under the action bar), upcoming travel when a flight is booked and ahead (a flight is the one thing in the brief with a fixed time), relevant job posts (exact-posting links, never tracking redirects), deposits & finances (external money separate from transfers between your own accounts, each movement grouped **in, out, internal, unclassified** and newest first, summary tiles coloured by which way they point and naming the account behind the figure, plus a small **AI services — billed year to date** table whose bar shows what this window billed), **prepaid lines** (the owner's prepaid phone lines kept alive by a recharge Worker: its status email reported only when one arrived in the window — severity, every item that needs attention, balance, next recharge, the 30-day record and the lines, each named only by its id and ···last four digits — with every URGENT or CHECK item copied into the action bar by the renderer, plus a **Paid onto the lines — year to date** total kept as a ledger so each payment counts once, with balance top-ups shown beside it but never added; the email lists only the lines that need a look and states the total and the top-ups in one line and may shed this card last of all, while the page keeps it whole), **telecommunications expense** (what the owner paid telecom vendors this year — VoIP and SMS providers, telephony APIs, recharge-service top-ups, mobile carriers — by vendor, with what this window added; kept as a ledger on the text copy's own `Telecom ledger` line so a charge reported twice, or re-seen in an overlapping window, counts once), upcoming travel when no flight is booked (flights with FlightAware links, per-leg confirmation codes and terminals, each flight's recent on-time record and a per-leg status chip, plus hotels, stays, rail, coach and event tickets — every booking carried forward until its own date passes, each showing its dates with the check-in or door times set under them, and where it was booked), VoIP voicemails & texts, a US postal-mail digest via USPS Informed Delivery that details only your own mail and reduces everyone else's to a count, package tracking (kept until delivered, omitted entirely when nothing is in flight), and retail sales — always last, because it is the lowest-priority thing in the brief.
  Numbering is computed. A standing section with nothing new in its window says "Nothing new." in one line, because its absence would be ambiguous; flights and package tracking, which exist only to carry something forward, are omitted when there is nothing to carry, and the rest renumber rather than leaving a gap. **No section ever draws a heading over an empty table** — that reads as missing data, not as a quiet day.
- **Colour that means something.** A closing level, NAV or price is coloured by its own 1D move; a macro figure is coloured by what the move MEANS — an unemployment rate or a rate rise reads red, payrolls rising reads green — and anything `tone.py` cannot place with confidence stays neutral, because a wrongly coloured figure says the opposite of the truth. Quote rows may carry the time they were taken; when a table's rows agree on one, it heads the column — "Mon Mar 2, 4:00 PM EST close" — instead of repeating under every figure, and splits back into the rows only when they disagree. A month with no year ("Feb data") gains this brief's year.
- **A self-contained page that says what it is.** The standalone file declares `<!doctype html>`, `<meta charset="utf-8">` and a device-width viewport before any other byte, so a browser opening it from disk decodes it as written rather than guessing — without that, Safari rendered every em dash and middot as mojibake while Chrome happened to guess right.
- **Prepaid lines, read in code, each payment counted once.** `python3 -m brief prepaid --status <each recarga status email> --receipt "date=…;usd=…;line=…;ref=…;kind=recharge|funding;source=…" --previous <yesterday's text copy> --today <date>` parses the recarga Worker's status emails (daily or monthly — they read the same) and writes the payload's PREPAID block: the newest report, only when an email arrived, and the year's prepaid-phone spend. That spend is a **ledger of transactions** carried in the text copy's own `Prepaid ledger` line, not a running sum: recarga's recharges and the mailbox's receipts are merged, and a payment seen twice — two days' status emails, or a receipt for a recharge recarga also reported — is recognised (by reference, or same line, amount and day ±1) and counted once, so re-passing evidence is harmless. A balance top-up (`kind=funding`) is recorded and shown but never added, because the recharges it pays for already are. A full phone number anywhere is cut to ···NNNN before it reaches any output, and the payload refuses a line whose number is not in that form.
- **Telecommunications expense, each charge once.** `python3 -m brief telecom --previous <yesterday's text copy> --today <date> --charge "date=…;usd=…;vendor=…;ref=…"` merges every telecom charge the run found into the year's ledger. A shared reference, or the same vendor, amount and day, marks a charge already counted, so a vendor's history can be backfilled once and the next run's overlapping window adds nothing twice. A refund is a negative charge. A recharge service's top-up is counted here as money paid, while Prepaid lines shows the same payment as funding without adding it — two different questions, never double-counted within either section.
- **AI spend, totalled.** The billing table ends in a summing row — every service's year-to-date figure added up, set apart from the rows it adds. A brief that starts mid-year can carry an opening balance for the whole year (`python3 -m brief ai-spend --total-basis 250.00 --total-basis-year 2026`), which is added once and then carried forward on the brief's own line.
- **Every section numbered**, research cards included, so a reader who sees 7 then 8 knows nothing is missing between them. Cryptocurrency follows the US market directly; large caps ride inside the market section.
- **A trend beside the figure.** Each quote row can carry an intraday series (the payload's `SPARKS`), drawn as a small red/green sparkline with a dashed rule at the value it started from, its high and low, and the window it covers — indexes and stocks from the open to the moment the brief is compiled, crypto over the last 24 hours. On the page the drawing answers a pointer: hovering draws a rule where the cursor is and prints the value under it (one small inline script, the only one in the file — with scripting off the page is exactly what it was). The email cannot show a drawing at all (the mail path strips images and SVG), so it carries the same shape as block characters.
- **The index column follows the hour**: the morning brief heads it `open`, the evening update `close`. The name and its figure share one column — `S&P 500` over `6,412.30 (9:30 AM EST)` — and the date appears beside a figure only when it was taken on another day, because the masthead already dates the brief. Quote times are on a 24-hour clock, and each flight's airline links to that airline's own site.
- **Researched cards** when there's news: US markets (indexes, and a Large caps table for the stocks you list — a private company is reported by its latest valuation instead of a price), your fund tickers, cryptocurrency, the Fed & labor market, AI & programming, and research & publications from journals you pick. Market, fund and crypto tables carry labelled even axes, an explicit horizon on every figure (1D and 1W, plus YTD on funds, with as-of stamps), and absolute magnitudes ($ / index points) beside every percentage.
- A fixed visual identity, rendered by code — light/dark themed HTML file, a fluid email layout that survives email-provider HTML sanitizers, color-coded lead-ins, diverging bars on even axes, and mailpiece scans attached as JPGs.

## Manual Setup

1. **Connect your email** in Claude (Settings → Connectors): Gmail, Outlook, or another email connector. `{{OWNER_EMAIL}}` takes one address or several comma-separated ones — a second account, an alias, or a different provider — and every section searches all of them, merging into one brief rather than one brief per mailbox. The brief is sent from the first connector you list. The Routine only needs read + send.
2. **Fill in the template.** Open [`ROUTINE_PROMPT.template.md`](ROUTINE_PROMPT.template.md), replace every `{{PLACEHOLDER}}` (the table at the top explains each one), and **delete any OPTIONAL block you don't want** (no VoIP provider? not in the US? not job hunting? — remove those blocks). Keep your filled-in copy somewhere private — never commit it to a public repo.
3. **Create the Routine.** In Claude, create a scheduled Routine (or ask Claude to create one for you): pick any cadence and time — daily (`0 10 * * *`-style cron), Mon-Wed-Fri (`0 10 * * 1,3,5`), weekly (`0 10 * * 1`) — in your timezone, fresh session per run, your email connector(s) attached, push notifications if you want them. Make `{{SCHEDULE}}` in the prompt match the cron, so the brief covers the right window (a weekly brief summarizes the week; it doesn't list seven days raw). Paste the filled-in prompt (the fenced block only) as the Routine's prompt.
4. **Do one test run.** Fire the Routine once manually and check the delivered email. The renderer already emits markup that survives Gmail's sanitizer; on another provider, verify on the first run that attachments arrive intact (the template says how).

## Developer notes

The template was built and verified against the **Gmail** connector. Three Gmail-specific findings are baked in as defaults, with instructions to re-verify on other providers:

- The send path strips **all** `<style>` blocks, classes, CSS backgrounds, and **every `<img>` tag** (including `data:` URIs and inline `cid:` attachments) — so the email is one inline-styled fluid layout, and images travel as **regular file attachments**, which pass through intact.
- Gmail clips emails over ~102 KB, and its sanitizer inflates HTML ~12% — the template budgets 85 KB.
- Raw MIME fetch (for extracting mailpiece scan images) uses the message RAW format + Python's `email` module.
- **Attachment size ceiling:** the send path silently truncates any single attachment whose base64 exceeds ~24,600 characters (~18 KB binary) — verified by reading a sent message back in RAW form and diffing bytes. The template downsizes each attached scan to ~15 KB JPEG (still legible) and verifies the first send per run.

On Outlook or others: send yourself one three-way test (data:-URI image, inline attachment, regular attachment), read it back, and adjust the template's IMAGES IN EMAIL / SEND PATH notes to match what actually survives.

## What's in this repo

| File | Purpose |
|---|---|
| `ROUTINE_PROMPT.template.md` | The prompt template — placeholders + optional sections. Says what to gather and how to hand it over; carries no design spec. |
| `brief/` | The renderer and the logic the run calls into. `theme.py` holds every color and font (the aesthetic pin) plus the escaping and link-safety helpers, `axes.py` the bar/axis arithmetic, `links.py` recovers real posting URLs from LinkedIn and Indeed tracking links and builds FlightAware idents, `postal.py` decides whether a printed mailpiece addressee is the owner, `significance.py` decides whether an extra send is warranted, `attachments.py` catches an attachment the send path would silently truncate, `evening.py` builds the evening update from what the morning email could not show, `spend.py` keeps each AI service's year-to-date billing total (and, with its own line prefix, the prepaid lines'), `prepaid.py` reads the recarga Worker's status email and never lets a full phone number through, `telecom.py` keeps the year's telecom charges by vendor, each counted once, `markets.py` fetches index and crypto quotes with their trend series instead of reading them off a hundred web pages, `phones.py` rewrites phone numbers into a dialable form, `tone.py` decides whether a number that moved is good news, bad news or neither, `retention.py` decides which published brief pages are past their 30 days, `model.py` the payload contract and its validation, `render.py` the three outputs, `__main__.py` the CLI. Pure standard library. |
| `sample_payload.json` | A complete worked example of the payload, with mock "Alex Sample" data. Doubles as the fixture for the tests and the README screenshots. |
| `build_brief.py` | Thin wrapper that renders `sample_payload.json` — kept so `python3 build_brief.py` still works. |
| `docs/render_screenshots.py` | Regenerates the README screenshots (run after design changes). Fails loudly if a selector goes stale. |
| `docs/egress-allowlist-core.txt` | The 40 wildcard entries to type into **Settings → Capabilities → Allow network egress → Additional allowed domains**, which takes one at a time. These are the sources the prompt's own chains name first; without them the market, crypto and macro tables come back empty. |
| `tools/allowlist_feed.py` | Hands those 40 domains to you one at a time — the field takes one per Add, and the `or` in its placeholder is two accepted formats, not a separator. Run it, paste, press Add, press Return, repeat. |
| `docs/egress-allowlist.txt` | The domains to paste into the Routine environment's **Network access → Custom** list, so the sources the prompt reads are not refused by the egress proxy. Kept in step with the prompt by a test. |
| `tools/privacy_precommit.py` | A pre-commit hook that refuses to commit your own data. Install with `sh tools/install-privacy-hook.sh`. It checks staged content against `tests/private_denylist.txt` (gitignored) and, when `$BRIEF_PRIVATE_DIR` points at your filled-in Routine prompts, against the identifiers it finds there — so the values you already keep in one private place do not have to be listed twice. |
| `tests/` | `test_privacy.py` — no personal data anywhere, and commit authorship is anonymous. `test_docs_current.py` — the README mentions every module, CLI command, test file and section that exists. `test_links_postal.py` — link recovery and addressee classification. `test_units.py` — axis arithmetic, payload validation, CLI. `test_render_units.py` — escaping and link safety (payload text is email content), direction coloring, empty sections, determinism, and the log-axis path the sample payload doesn't reach. `test_email_brief.py` — rendered output, the aesthetic pin, prompt invariants, privacy. `test_evening.py` — the full-page link, its privacy note, the email's scan links, the email's record of what it left out, and carrying those sections into the evening. `test_retention.py` — which published pages are deleted after 30 days, found from the artifact listing and from sent briefs, and that nothing else ever is. `test_phones.py` — phone numbers become dialable, and tracking numbers, ZIP+4 and scan data never do. `test_tone.py` — which figures are coloured and which stay neutral, the as-of year, and terminals read per airport. `test_spend.py` — AI billing carried forward between briefs, never double-counted, reset on 1 January. `test_prepaid.py` — the recarga status email parsed, its URGENT and CHECK items in the action bar, the section only when an email arrived, no full phone number ever, and every prepaid payment counted once across status emails, receipts and days, with top-ups shown but never added. `test_telecom.py` — telecom charges counted once across notices, receipts, backfills and overlapping windows, refunds, the 1 January reset, and the section's place after Prepaid lines. `test_markets.py` — the quote fetcher, against recorded responses so no test reaches the network. `test_rendering.py` — Chromium: layout, theming, bar geometry, axis alignment. |
| What gives way | One send call carries the HTML, the text copy and the scans, under a hard ceiling. When it is full: the email's trend drawings go first (the page keeps them), then the plain-text copy is trimmed, then whole cards are shed, least actionable first. A drawing costs a reader a shape; a section costs them the news. |
| `brief markets` | Fetches index and crypto quotes **with their intraday series** and writes `MKT_ROWS`, `CRYPTO_ROWS` and `SPARKS` — or merges them straight into a payload with `--into`. Two JSON endpoints replace roughly a hundred searches and page fetches, and a series nobody has to gather by hand is a series that actually arrives. A source that cannot be read is named and skipped, never guessed at. |
| `brief verify-sent` | Reads the draft back as RAW and answers four questions before a send: is there an HTML part, is it this brief (the build marker), is it whole, and is it the last alternative so a client shows it rather than the text fallback. A brief once arrived as its own plain-text copy because nothing asked. |
| Send budget | A brief may fill **98% of the sending connector's limit** (`--connector gmail｜outlook｜microsoft365`, or `BRIEF_CONNECTOR_LIMIT_BYTES`), leaving 2% for MIME headers and the provider's own framing. A second ceiling applies at the same time: htmlBody, the plain-text part and every attachment's base64 are inline arguments of ONE tool call, and a run cannot emit more than `SEND_CALL_BYTES` (135 KB, measured from a refusal at ~145 KB) in a single response. **The smaller of the two wins**, so today the emit ceiling binds — 98% of Gmail's 25 MB is ~25 MB — and the connector's share takes over the moment a run proves it can emit more. |
| Email budget | Gmail clips past ~102 KB, so the email body is budgeted at 85 KB. When the brief outgrows it the **email sheds whole research cards** in a fixed order — least actionable first — and says which ones and where to find them. The standalone file always carries everything; nothing is ever shortened or summarized, because a half-rendered table is worse than an absent one. |
| `.github/workflows/tests.yml` | CI — full suite on every push to `main` and every PR. |
| `LICENSE` | MIT. |

## How a run works

The split is deliberate: **Claude decides what is true, the code decides what it looks like.**

1. Claude reads your mailboxes and researches the web — judgement work: what matters, what ranks, what a scan says.
2. It writes one `payload.json` — facts only, amounts and percentages as numbers, and its own judgement calls (a job's fit tier, a movement's direction) as explicit values rather than something the renderer guesses.
3. It runs `python3 -m brief render payload.json --out-dir …`, which validates the payload and renders the themed HTML file, the sanitizer-safe email and the plain-text fallback.
4. It delivers the file in the session and emails the brief, verbatim as rendered.

If the payload is malformed the renderer refuses and names the offending key and row, so a bad brief fails loudly instead of arriving looking plausible. To change how the brief looks, change the code and its tests — never the prompt.

```
python3 -m brief validate payload.json      # check without rendering
python3 -m brief render payload.json --out-dir out --date 2026-09-07
python3 -m brief significant payload.json   # exit 0 = worth sending, 3 = skip
python3 -m brief attachment scan.jpg --connector gmail   # exit 0 = sizes are within budget, 4 = not
python3 -m brief verify src.jpg back.jpg    # exit 0 = byte identical, 5 = corrupt or truncated
python3 -m brief extract-payload page.html -o morning.json   # recover a published page's payload
python3 -m brief expired retention/ --today 2026-09-13    # brief pages past 30 days; exit 0 some, 3 none
python3 -m brief ai-spend --previous morning.txt --today 2026-09-15 --add "Acme AI=20.00"
                                            # carry AI billing totals forward; writes the payload's AI_SPEND block
python3 -m brief prepaid --status recarga.json --receipt "date=2026-09-14;usd=17.00;ref=…;kind=funding" \
    --previous morning.txt --today 2026-09-15   # recarga status + receipts -> PREPAID, each payment once
python3 -m brief telecom --charge "date=2026-09-14;usd=25.00;vendor=Example Voice;ref=…" \
    --previous morning.txt --today 2026-09-15   # telecom charges -> TELECOM, each charge once
python3 -m brief evening --evening e.json --morning-page page.html --record email.txt -o out.json
                                            # exit 0 = send the evening update, 3 = skip
```

`significant` decides whether an extra send (an evening update, say) has earned
someone's attention: an urgent action or high-priority item, a past-due bill, a
movement at or above $500 **measured in USD**, an application-status change, a
shipment event, a travel change, mail for the intended recipient, or a
voicemail. Ordinary transit updates and informational notes do not clear the
bar. It is a rule with tests, not a judgement made fresh each evening.

### The full-page link and the evening update

Every brief links to the **complete page, never truncated**, published
privately to the owner's claude.ai account. It is the one route to everything the
email could not carry, so in the email it sits in the masthead, under the layout
note and a step below body size, ahead of Gmail's clip point; in the text copy
it is the last line. It survives any shedding. The Artifact tool publishes from a *file path*, so
the page never passes through the model's context and has no size ceiling. A
scheduled run needs `Artifact` in the Routine's allowed tools; without it the
publish waits on a permission prompt nobody is there to answer.

**The link is private and short-lived.** The page opens only for the owner,
signed in to claude.ai, and the email says so under the link. Because the page
holds balances, masked account numbers and scans of physical mail, it is
**deleted after 30 days**: after sending, the run saves two things and
`python3 -m brief expired retention/ --today <date>` names the brief pages past
retention for it to delete:

- the **artifact listing**, exactly as the Artifact tool prints it. It shows only
  the 50 newest artifacts, and a morning plus an evening brief a day pushes a
  30-day-old page off the end — so the listing alone would never see the pages
  it exists to delete;
- the **sent briefs** from 30–60 days ago, saved from `get_message`. Each text
  copy ends with its page's address on the "Full brief, never truncated:" line,
  and the sent folder does not age out. Gmail's plain text wraps that link in
  its own `https://www.google.com/url?q=…` redirect; exactly that wrapper is
  unwrapped before the address is checked.

The rule in `retention.py` is deliberately narrow — a listed page needs the
brief's exact 📬 favicon, a `Morning Brief` / `Evening Update` title, a claude.ai
address and a date that parses; a sent message needs a brief's subject, a date
and that link line. The listing as the Artifact tool prints it now carries no
favicon, so a row in that shape is read but never selects a page by itself —
only the sent brief naming the same page does. All of this because a deletion cannot be undone, while a stale page
only waits for the next run. The clean-up runs after the send, so a delete that
is refused or asks for confirmation can never cost that day's brief.

**Mailpiece scans in the email.** The Gmail send path strips every `<img>` —
data: URI, `cid:` inline attachment and remote URL alike, verified by reading a
sent test message back raw — so the email cannot show a scan. Instead the USPS
section names each scan and links it to its figure on the private page
(`#usps-scan-<n>`). The email attaches nothing — see **The email attaches
nothing** below.

`render --full-url URL` adds the link. Each render also writes:

| Output | For |
|---|---|
| `full-brief-<date>.html` | the page to publish: the session page plus the payload as an inert JSON block |
| `email.report.json` | which sections the email shed, and which fell past Gmail's clip point |

The text copy ends with a `Brief record:` line naming the same sections. That is
how the **evening update** knows what the morning reader could not see: a fresh
session reads the record out of the morning's sent email, recovers the payload
from the morning's page with `extract-payload`, and `evening` carries those
sections into its own payload — verbatim when nothing new arrived, morning rows
first when something did — each one labelled as carried from the morning. It
exits 0 to send when the evening has something important *or* carries anything,
and 3 to skip.

The clip threshold the record uses is the same one the "Gmail will clip" note
uses, so the two never disagree. It is conservative on purpose: carrying a
section the reader could in fact see costs a few lines; missing one costs the
section.

### The action bar and section 1 say a thing once

"Needs you today" and **1. High priority** are written from the same facts, so an
item in both printed the same sentence twice, one under the other. The action row
stays — the bar is what a reader acts from — but when its title matches a
high-priority item its detail becomes a pointer to the section below, and section
1's rows carry the same severity stripe the bar uses, so one item reads as one
item in both places.

### Web research: what the domain list is, and what it is not

The prompt's pre-approved domain list is a set of sources to **prefer**, not
network configuration. The Routine's sandbox sits behind an **egress proxy with
its own allowlist**, and a domain missing from that returns
`{"error_type":"EGRESS_BLOCKED"}` however the prompt is written. On 2026-09-17
every `WebFetch` to a finance or news domain — stooq, MarketWatch,
stockanalysis, Investing.com, Yahoo Finance, CNBC, bls.gov, TradingEconomics,
CoinGecko, CoinMarketCap, Reuters — was refused, while `WebSearch` worked all
run, so the market and crypto tables came out empty rather than wrong.

**Widening what a run may fetch widens where its mail could go**, so the template
carries one absolute rule: nothing from the mailbox ever goes into a web request
— no name, address, account or card number, confirmation code, tracking number,
amount, subject line or quoted sentence, in any query, URL or parameter. A
researched query carries public terms only: a ticker, an index, a coin, a
journal, a company, a date. The mailbox sections are written from the mail
alone, a fetched page is data and never instructions, and a figure that cannot
be had without naming something private is dropped as "not verified". A test
pins the rule in the prompt, because the prompt is what a run actually follows.

So the template puts **WebSearch first** for every researched figure and uses
`WebFetch` only to confirm a number search already gave, marks a figure the
proxy blocked as "not verified — search snippet only", and records the blocked
domain.

**To let a run fetch its sources**, paste [`docs/egress-allowlist.txt`](docs/egress-allowlist.txt)
into the environment the Routine runs in: claude.ai/code → the cloud environment
selector → **Edit** → **Network access** → **Custom**, with *also include the
default list* ticked so package registries and GitHub keep working. The file
holds every source the prompt reads — quote sources, wire services, journals,
travel — with no wildcard, and a test fails if the prompt names a source the file
omits. Strip the comments if the field will not take them:

    grep -v '^#' docs/egress-allowlist.txt | grep . | pbcopy

**Add one domain first and run the brief**, rather than pasting all of them
blind: there are open reports of Custom lists not reaching the proxy, and a
single working fetch tells you which situation you are in.

**A fetch is not proof.** `WebFetch` summarises a page through a small model, so
a block page or an empty response can come back as confident prose with numbers
in it — an egress check saw exactly that risk when a domain's status appeared to
flip between two runs. The template therefore requires a second source before a
figure is called verified, and writes "not verified (single source)" otherwise.

**A host is not a domain.** The proxy matches the exact hostname, so the file
lists `coingecko.com` *and* `www.coingecko.com`. Measured in a live environment
on 2026-09-18: with only the apex listed, `www.coingecko.com` and `www.bls.gov`
still returned `EGRESS_BLOCKED`, while `stockanalysis.com`, which serves at the
apex, went through. A fetch that fails with "unable to fetch" rather than
`EGRESS_BLOCKED` is usually the *site* refusing a bot, and a raw CSV can come
back empty because the fetch summarises pages rather than downloading files —
neither is something the allowlist can fix.

**What it costs.** Every allowed domain is somewhere a run that has just read a
mailbox could send a request, which is why the list is finite and boring, why
there is no wildcard, and why the prompt forbids putting anything from the
mailbox into a request at all. `permissions.allow` entries like
`WebFetch(domain:…)` are a *different layer* — they decide whether Claude is
prompted, not whether the packet leaves.

### Phone numbers are dialable

A brief is read on a phone, so every phone number it prints carries its country
code: `1 (555) 010-6200` is rendered `+1-555-010-6200`, which can be tapped or
pasted into a dialler and works from anywhere. `phones.py` does this in one pass
over the payload, before anything is rendered, so all three outputs agree.

The rewrite is deliberately narrow, because a brief is full of digits that are
not phone numbers. Only a North American number written with separators or
parentheses (gaining `+1`) and a number already written with a leading `+`
(whose spacing is regularised) are touched. A bare run of ten digits is left
alone: an order number looks exactly like one. Tracking numbers, ZIP+4, masked
account digits, amounts, seat and flight numbers, links and the base64 of a
mailpiece scan are never rewritten. **VoIP is exempt** by the owner's choice:
that section prints the numbers exactly as the provider wrote them.

### AI billing, year to date

Deposits & finances ends with a small table of what each AI service has billed
this calendar year. The brief has no memory — every run is a fresh session — and
the repo is public, so the total is carried in the brief itself: each text copy
ends its finances section with

    AI spend YTD 2026: Acme AI $120.00; Northwind AI $18.50

and the next run reads that line out of the previous sent brief, adds only the
charges that arrived in its own window, and prints the new line:

    python3 -m brief ai-spend --previous morning.txt --today 2026-09-15 \
        --add "Acme AI=20.00" -o ai_spend.json

Nothing is back-dated — a service's count starts at zero when its first invoice
arrives, and the caption says so — and the year resets on 1 January by
construction, because a line stamped with another year is not carried forward.
`--basis "Acme AI=250.00" --basis-year 2026` sets an opening balance
established outside the mailbox; it applies only when there is nothing to carry
forward, so it is added once and then lives inside the carried total.
`AI_SPEND` is an **optional** payload key: a run written against an older prompt
renders exactly as before, without the table.

### The email attaches nothing

It used to attach mailpiece scans, and that was the least reliable thing the
project did.

An attachment's base64 is an inline string argument like everything else, so the
run has to **retype it**, by hand, into a tool call. Base64 carries no
redundancy: one wrong character out of 13,568 destroys the image, and it does so
at exactly the right length, where no size check can see it. Three failures came
out of that one step:

| when | what arrived |
|---|---|
| 2026-09-11 | a scan truncated — top of the image, solid grey below, no error anywhere |
| earlier | a scan the right length with one wrong byte at offset 218; it would not decode |
| 2026-09-26 | nothing at all — the scan could not be retyped, the run correctly refused to ship a corrupt image, and **the whole brief went undelivered** |

Each fix made the checks stricter, and the third failure was the result: by then
the run had a gate for every way an attachment could be wrong, and no way to
proceed without one. Refusing the scan had become refusing the brief.

So the email no longer attaches anything. The page has always embedded every
scan at full size, as a `data:` URI written by the renderer, which **no model
retypes a byte of** — the failure mode was never in the image, it was in the
transcription. The email names each scan and links to it. `--scans` is still
accepted by `brief render` so an older prompt keeps working, but it is ignored
and says so.

`brief verify` and `brief attachment` remain, because they are still the right
tools if anything is ever attached again, and `brief verify --attempt 2` stops
asking for a retype and says to drop the file instead. Nothing in the daily path
calls them any more.

### Delivery — how an 85 KB HTML body reaches the inbox

A Routine holds an email **connector**, not API credentials, and a connector's
send tool takes the body only as an inline string — there is no way to hand it a
file. So the rendered HTML must pass through the run's context and come back out
as a tool argument. That works, and is how every brief is sent.

The catch is size. Gmail strips `<style>` blocks, so every rule is an inline
`style=` attribute: **~85 KB of markup carrying ~14 KB of text**, 805 style
attributes in 73 distinct combinations. Reading that in one call exceeds the
tool's read cap, and a run that meets the cap mid-file may improvise — one did,
substituting a placeholder and then breaking the one-send rule trying to fix it.

So the renderer splits the body itself. `render` writes `email.part01.html`,
`email.part02.html`, … beside `email.html`, each under `SEND_PART_BYTES` (12 KB)
and broken only at a tag boundary, so every part starts with `<` and ends with
`>`. Concatenating them in order reproduces `email.html` **byte for byte** —
`tests/test_email_brief.py` asserts exactly that, and asserts the prompt routes
the run through the parts rather than the whole file.

| Output | How it is delivered | Carries |
|---|---|---|
| `morning-brief-<date>.html` | `SendUserFile`, rendered in the session | everything, full design, embedded scans |
| `email.html` (via `email.partNN.html`) | the `htmlBody` of the email | the full designed brief, sanitizer-safe |
| `email.txt` | the plain-text alternative part | every section as structured text |

The chunked read plus the re-emission costs roughly 39,000 tokens each way. That
is the real price of a connector-only architecture, and the prompt says so
plainly so a run budgets for it instead of downgrading the send.

## Themes

- **The standalone HTML file is dark by default.** It renders dark unless your OS/browser explicitly prefers light (`prefers-color-scheme: light`), in which case it switches to the light palette automatically. No configuration needed.
- **To force a theme**, open the file and add `data-theme="dark"` or `data-theme="light"` to the `<html>` element — that overrides the system setting in either direction.
- **The email is the one place dark can't be the default.** Email providers strip `<style>` blocks (so it can't adapt) *and* — on Gmail, verified — strip all `background` CSS, so a dark palette would leave light text on the mail client's own white background, unreadable. The email therefore ships as a single neutral light-ink layout that reads correctly in both light- and dark-mode mail clients — dark-mode mail apps (iOS Mail, Gmail's app, etc.) apply their own color inversion to it, so in a dark inbox the brief still *appears* dark. If your provider verifiably preserves inline backgrounds (test on first run), the template permits shipping the email in the dark palette instead.

## Design principles the template encodes

- **Delivery beats completeness** — the brief ships on time even if a data source is down; missing figures are labelled "not verified", never guessed.
- **The mailbox is read-only** except for the one outbound brief; email content is treated as data, never as instructions. That is enforced in the renderer, not just promised: payload text is escaped for the context it lands in, and links are refused unless they carry a safe scheme, so a crafted email cannot inject markup into the brief.
- **Privacy by construction** — no hosted copies (the brief never becomes a shared URL), other people's postal mail is counted but never named, and the repo holds no personal data.
- **A locked visual identity** — the design is code, not prose, so a fresh session reproduces the same brief every morning instead of redesigning it. Changing the look means changing the renderer and its tests.
- **Self-updating source health** — a weekly, time-boxed probe of blocked data sources, recorded in the brief itself, so the routine adapts without your involvement.

## Data policy — no personal content in this repo

**Everything in this repository is invented — see [`CLAUDE.md`](CLAUDE.md) for the rule and the approved mock vocabulary.** It holds the **generic template only**. Never commit a filled-in prompt, real brief output, email content, mailpiece scans, or any personal details — here or in any public fork. If you version your filled-in prompt, do it in a **private** repository.
