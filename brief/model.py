"""The payload contract between the Routine and the renderer.

The Routine gathers the facts and writes ONE JSON file. This module is the
contract for that file: it says which keys must be present, what shape each
one has, and it fails loudly with a precise message when something is missing
or malformed. A brief that renders the wrong shape silently is worse than one
that refuses to render, because nobody checks a brief that looks plausible.

Stdlib only — no jsonschema, no dependencies to install in a Routine run.
"""
import json
import re as _re

# key -> (kind, per-row arity or None, human description)
#   "rows"   list of tuples/lists, each of the given length
#   "dicts"  list of dicts, each carrying the given required keys
#   "map"    dict of str -> str
#   "mapl"   dict of str -> list of str
#   "obj"    dict carrying the given required keys
#   "str"    plain string
SPEC = {
    "MAST":       ("obj", ("title", "dateline", "revised", "tz", "window", "slot", "run", "note"), "masthead stamps"),
    "ACTIONS":    ("rows", 3, "action-bar rows: (severity, title, detail)"),
    "HIPRI":      ("rows", 3, "high-priority blocks: (severity, title, [items])"),
    "JOBS_TOP":   ("rows", 7, "ranked job leads: (role, company, comp, location, source, fit, link)"),
    "JOBS_STATUS": ("rows", 3, "application status: (title, meta, detail)"),
    "JOBS_OTHER": ("rows", 4, "lower-fit leads: (role, company, location, link)"),
    "JOBS_RANKED_NOTE": ("str", None, "what the ranking was based on"),
    "JOBS_TEAL_LABEL": ("str", None, "legend text for the teal color"),
    "JOBS_LEGEND_FIT": ("str", None, "legend text for the fit badges"),
    "ALIGNERR":   ("str", None, "gig-platform digest summary"),
    "JOBS_SKIPPED": ("str", None, "what was skipped as off-target"),
    "FIN_SUMMARY": ("rows", 3, "summary tiles: (label, value, detail)"),
    "FIN_MOVES":  ("rows", 8, "money movements: (when, payee, detail, amount, currency, usd, direction, sign)"),
    "FIN_NOTES":  ("list", None, "bills/statements bullets"),
    "FIN_INTERNAL": ("str", None, "internal-transfer summary line"),
    "FLIGHTS":    ("obj", ("airline", "conf", "pax", "booked", "legs", "note"),
                   "upcoming flights. RE-VERIFY EVERY LEG ON EVERY RUN - the previous brief is "
                   "a list to check, not evidence: read each airline/agency email's PDF "
                   "attachments (some carry the dates and flight numbers ONLY in the PDF), "
                   "search since the booking date by record locator and sender for changes, "
                   "cancellations, refunds and credits, show changed legs with their NEW times, "
                   "and give every leg a \"status\" starting Confirmed, Changed, Unconfirmed "
                   "or Cancelled (a cancelled leg shows once, then is dropped)"),
    "VOIP":       ("obj", ("headline", "messages", "notes", "last_msg", "last_acct"), "VoIP: headline, message rows, notes, last inbound message, last provider notice"),
    "USPS":       ("obj", ("headline", "pieces", "counts", "note"), "postal digest"),
    "USPS_SCANS": ("rows", 2, "mailpiece scans: (data-uri, caption)"),
    "PKG":        ("rows", 6, "shipments: (carrier, tracking, item, recipient, status, eta)"),
    "PKG_NOTE":   ("str", None, "package section note"),
    "RETAIL":     ("obj", ("sub", "rewards", "items"), "retail: subtitle, rewards line, offer rows"),
    "MKT_ROWS":   ("rows", (8, 9), "indexes: (name, close, pts1d, pct1d, pts1w, pct1w, pts_ytd, pct_ytd) "
                                   "and an optional as-of time last"),
    "FUNDS":      ("rows", 11, "funds: (ticker, name, nav, amt1d, pct1d, amt1w, pct1w, amt_ytd, pct_ytd, asof, note)"),
    "STOCKS":     ("rows", (8, 9), "large caps: (ticker, price, amt1d, pct1d, amt1w, pct1w, amt_ytd, "
                                   "pct_ytd) and an optional as-of time last"),
    "MACRO_ROWS": ("rows", 4, "macro indicators: (indicator, latest, change/context, as-of)"),
    "JOBS_SECTORS": ("rows", 4, "labor market by sector: (sector, change, context, as-of)"),
    "MACRO_NOTE": ("str", None, "sourcing note for the macro and labor figures"),
    "MKT_BULLETS": ("list", None, "market bullets"),
    "CRYPTO_ROWS": ("rows", (8, 9), "coins: (name, price, pct1d, amt1d, pct1w, amt1w, pct_ytd, amt_ytd) "
                                    "and an optional as-of time last"),
    "CRYPTO_NOTE": ("str", None, "crypto sourcing note"),
    "CRYPTO_BULLETS": ("list", None, "crypto bullets"),
    "AI_ITEMS":   ("rows", 3, "AI items: (title, detail, link)"),
    "JOURNALS":   ("str", None, "journals scanned"),
    "JOURNAL_ITEMS": ("rows", (6, 7), "papers: (journal, title, authors, date, takeaway, link"
                     ", and optionally the first author's institution)"),
    "ALLOWLIST":  ("map", None, "domain allowlist block"),
    "SOURCES":    ("mapl", None, "sources, grouped"),
}

# Keys a payload MAY carry. They are validated when present and ignored when
# absent, so a run written against an older prompt still renders - a new section
# must never turn every existing payload into a refusal at 10am.
OPTIONAL_SPEC = {
    "AI_SPEND": ("obj", ("year", "rows"), "AI billing year to date: year, rows of "
                                          "(service, usd_total, usd_this_window, note) "
                                          "- the third field optional - plus an optional note, and an "
                                          "optional \"opening\": spend made this year that no row "
                                          "itemises, for a brief that started mid-year"),
    "PREPAID": ("obj", ("spend",),
                "prepaid phone lines (the owner's recarga Worker): build it with "
                "`python3 -m brief prepaid` - never by hand. \"spend\" is the "
                "year-to-date total of payments onto the lines, kept as a LEDGER of transactions "
                "carried in the text copy so a payment seen twice (a status email and a receipt, "
                "or two days' emails) counts once - pass EVERY recarga status email and EVERY "
                "prepaid-phone receipt found (--status, --receipt), re-passing is harmless; "
                "a balance top-up is --receipt kind=funding, shown but never added; "
                "\"report\" is present ONLY when a recarga status email arrived in the "
                "window, and is left out (never reported missing) on every other run"),
    "TELECOM": ("obj", ("year", "rows"),
                "telecommunications expense this year, by vendor - VoIP and SMS providers, "
                "telephony APIs, prepaid-recharge services (their balance top-ups count here), "
                "mobile carriers: build it with `python3 -m brief telecom --previous <last "
                "brief's text> --today <date> --charge \"date=;usd=;vendor=;ref=\" ...`, "
                "passing EVERY telecom charge found in the window. Charges are a ledger "
                "carried in the text copy, so a charge passed twice counts once"),
    "TRAVEL": ("rows", (6, 7), "non-flight reservations, kept until the date passes: "
                               "(kind, what, when, where, confirmation, link) and an "
                               "optional 7th field naming where it was booked"),
    # Keyed by the row's own first field - the index name, the fund or stock
    # ticker, the coin - so a series can be added to any table without widening
    # four different row shapes, and a row with no series simply has none.
    "QUOTE_CCY": ("obj", (), "the currency each quote table counts in, keyed by table: "
                             "{\"indexes\": \"USD\", \"funds\": \"USD\", \"stocks\": \"USD\", "
                             "\"crypto\": \"USD\"}. Absent means USD; a table is ONE currency"),
    "SPARKS": ("obj", (), "intraday series for the quote tables, keyed by the row's "
                          "name: {\"S&P 500\": {\"series\": [6410.2, ...], "
                          "\"window\": \"9:30 AM \u2192 1:14 PM ET\"}}"),
}

FIT_TIERS = ("strong", "related", "")

# As many relevant leads as the window produced, but a brief nobody scrolls to
# the end of is not a brief. 25 is the ceiling; there is no floor.
MAX_RANKED_LEADS = 25

# A movement's detail may be tiered across up to three lines: what it was, the
# account and restrictions, then the breakdown and FX. Critical detail should be
# formatted rather than dropped — but a fourth line is a paragraph, not a cell.
MAX_DETAIL_LINES = 3

FLIGHT_LEG_KEYS = ("date", "flight", "ident", "frm", "dep", "to", "arr", "fa")
# "stats" (the flight's recent on-time record) is OPTIONAL: when the source is
# unreachable the run omits the field, and the renderer drops the whole column
# rather than printing an apology in every row. "conf", "term" and "airline"
# are optional the same way: a leg's own confirmation code, its terminals, and
# who actually flies it when the flight number's prefix would mislead (a
# codeshare, a regional operator). The airline column is otherwise read from
# that prefix, so most runs need not state it. "status" is optional too: where
# the booking stands as of this run ("Confirmed", "Changed Dec 1 — new times
# shown", "Unconfirmed — no airline email since booking", "Cancelled — refund
# issued"). The renderer puts it on the leg itself, so a booking that moved or
# went quiet cannot read as settled.


class PayloadError(ValueError):
    """Raised with a precise, actionable message — never a bare KeyError."""


def _fail(key, why):
    raise PayloadError(f"payload key {key!r}: {why}")


def validate(payload):
    """Check the payload against SPEC. Returns it unchanged, or raises."""
    if not isinstance(payload, dict):
        raise PayloadError("payload must be a JSON object at the top level")
    missing = [k for k in SPEC if k not in payload]
    if missing:
        raise PayloadError("missing required key(s): " + ", ".join(sorted(missing)))

    for key, (kind, arity, desc) in SPEC.items():
        v = payload[key]
        if kind == "str":
            if not isinstance(v, str):
                _fail(key, f"expected a string ({desc}), got {type(v).__name__}")
        elif kind == "list":
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                _fail(key, f"expected a list of strings ({desc})")
        elif kind == "rows":
            if not isinstance(v, list):
                _fail(key, f"expected a list of rows ({desc})")
            for n, row in enumerate(v):
                if not isinstance(row, (list, tuple)):
                    _fail(key, f"row {n} is {type(row).__name__}, expected a list ({desc})")
                allowed = arity if isinstance(arity, tuple) else (arity,)
                if len(row) not in allowed:
                    _fail(key, f"row {n} has {len(row)} field(s), expected "
                               f"{' or '.join(map(str, allowed))} — {desc}")
        elif kind in ("map", "mapl"):
            if not isinstance(v, dict):
                _fail(key, f"expected an object ({desc})")
            for k2, v2 in v.items():
                if kind == "map" and not isinstance(v2, str):
                    _fail(key, f"value for {k2!r} must be a string ({desc})")
                if kind == "mapl" and not (isinstance(v2, list) and all(isinstance(u, str) for u in v2)):
                    _fail(key, f"value for {k2!r} must be a list of strings ({desc})")
        elif kind == "obj":
            if not isinstance(v, dict):
                _fail(key, f"expected an object ({desc})")
            absent = [k2 for k2 in arity if k2 not in v]
            if absent:
                _fail(key, f"missing field(s) {', '.join(absent)} ({desc})")

    travel = payload.get("TRAVEL")
    if travel is not None:
        if not isinstance(travel, list):
            _fail("TRAVEL", f"expected a list of rows ({OPTIONAL_SPEC['TRAVEL'][2]})")
        for n, row in enumerate(travel):
            if not isinstance(row, (list, tuple)) or len(row) not in (6, 7):
                _fail("TRAVEL", f"row {n} must have 6 fields (kind, what, when, where, "
                                "confirmation, link), or 7 with the booking source last "
                                "— use an empty string for a field the booking does not "
                                "state, never a placeholder")
            if not all(isinstance(x, str) for x in row):
                _fail("TRAVEL", f"row {n}: every field must be a string")

    telecom = payload.get("TELECOM")
    if telecom is not None:
        if not isinstance(telecom, dict) or not _re.match(r"^\d{4}$", str(telecom.get("year", ""))):
            _fail("TELECOM", "expected {year, rows, ledger} - build it with `python3 -m brief telecom`")
        for n, row in enumerate(telecom.get("rows") or []):
            if (not isinstance(row, (list, tuple)) or len(row) not in (3, 4)
                    or not all(isinstance(x, (int, float)) for x in row[1:-1])):
                _fail("TELECOM", f"row {n} must be (vendor, usd_total, usd_this_window, note)")
        for n, t in enumerate(telecom.get("ledger") or []):
            if (not isinstance(t, dict) or not isinstance(t.get("usd"), (int, float))
                    or not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(t.get("date", "")))
                    or not t.get("source")):
                _fail("TELECOM", f"ledger entry {n} must be {{date, usd, source (vendor), ref}}")

    prepaid = payload.get("PREPAID")
    if prepaid is not None:
        if not isinstance(prepaid, dict) or not isinstance(prepaid.get("spend"), dict):
            _fail("PREPAID", "expected {\"spend\": {...}, \"report\": {...}} - build it "
                             "with `python3 -m brief prepaid`")
        spend = prepaid["spend"]
        if not _re.match(r"^\d{4}$", str(spend.get("year", ""))) or not isinstance(spend.get("rows"), list):
            _fail("PREPAID", "spend needs a four-digit year and a list of rows")
        for n, row in enumerate(spend["rows"]):
            if (not isinstance(row, (list, tuple)) or len(row) not in (3, 4)
                    or not all(isinstance(x, (int, float)) for x in row[1:-1])):
                _fail("PREPAID", f"spend row {n} must be (service, usd_total, usd_this_window, note)")
        for n, t in enumerate(spend.get("ledger", [])):
            if (not isinstance(t, dict) or t.get("kind") not in ("recharge", "funding")
                    or not isinstance(t.get("usd"), (int, float))
                    or not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(t.get("date", "")))
                    or not _re.fullmatch(r"\d{0,4}", str(t.get("line", "")))):
                _fail("PREPAID", f"ledger entry {n} must be {{kind: recharge|funding, date, usd, "
                                 "line: last four digits or empty, ref, source}} - build it with "
                                 "`python3 -m brief prepaid`")
        report = prepaid.get("report")
        if report is not None:
            if not isinstance(report, dict) or report.get("severity") not in ("ok", "warn", "neg"):
                _fail("PREPAID", "report needs a severity of ok, warn or neg")
            for n, item in enumerate(report.get("attention", [])):
                if not (isinstance(item, (list, tuple)) and len(item) == 2):
                    _fail("PREPAID", f"attention item {n} must be [TAG, text]")
            for n, line in enumerate(report.get("lines", [])):
                if not (isinstance(line, (list, tuple)) and len(line) == 7):
                    _fail("PREPAID", f"line {n} must have 7 fields")
                if not _re.fullmatch(r"\u00b7{3}\d{4}|", str(line[1])):
                    _fail("PREPAID", f"line {n}: the number must be shown as \u00b7\u00b7\u00b7 and "
                                     "its last four digits, never in full")

    ccy = payload.get("QUOTE_CCY")
    if ccy is not None:
        if not isinstance(ccy, dict):
            _fail("QUOTE_CCY", f"expected an object ({OPTIONAL_SPEC['QUOTE_CCY'][2]})")
        known = ("indexes", "funds", "stocks", "crypto")
        for table, code in ccy.items():
            if table not in known:
                _fail("QUOTE_CCY", f"unknown table {table!r} - one of {', '.join(known)}")
            if not isinstance(code, str) or not 2 <= len(code.strip()) <= 6:
                _fail("QUOTE_CCY", f"{table}: expected a currency code like \"USD\", got {code!r}")
    sparks = payload.get("SPARKS")
    if sparks is not None:
        if not isinstance(sparks, dict):
            _fail("SPARKS", f"expected an object ({OPTIONAL_SPEC['SPARKS'][2]})")
        for name, spark in sparks.items():
            if not isinstance(spark, dict):
                _fail("SPARKS", f"{name}: expected an object with \"series\" and an "
                                "optional \"window\"")
            series = spark.get("series")
            if not isinstance(series, (list, tuple)) or len(series) < 3:
                _fail("SPARKS", f"{name}: \"series\" needs at least 3 numbers in time "
                                "order - two points are a line segment, not a trend")
            for v in series:
                if not isinstance(v, (int, float)) or isinstance(v, bool):
                    _fail("SPARKS", f"{name}: series values must be numbers, got {v!r}")
    ai = payload.get("AI_SPEND")
    if ai is not None:
        kind, needed, desc = OPTIONAL_SPEC["AI_SPEND"]
        if not isinstance(ai, dict):
            _fail("AI_SPEND", f"expected an object ({desc})")
        absent = [k for k in needed if k not in ai]
        if absent:
            _fail("AI_SPEND", f"missing field(s) {', '.join(absent)} ({desc})")
        if not _re.match(r"^\d{4}$", str(ai["year"])):
            _fail("AI_SPEND", f"year must be four digits, got {ai['year']!r} — it is what "
                              "resets the total on 1 January")
        if not isinstance(ai["rows"], list):
            _fail("AI_SPEND", f"expected a list of rows ({desc})")
        for n, row in enumerate(ai["rows"]):
            if not isinstance(row, (list, tuple)) or len(row) not in (3, 4):
                _fail("AI_SPEND", f"row {n} must have 3 fields (service, usd_total, note), "
                                  "or 4 with what this window billed third")
            for i in range(1, len(row) - 1):
                if not isinstance(row[i], (int, float)):
                    _fail("AI_SPEND", f"row {n} field {i}: must be a number, got {row[i]!r} "
                                      "— a formatted string can be neither added up nor plotted")

    for n, row in enumerate(payload["VOIP"]["messages"]):
        if not isinstance(row, (list, tuple)) or len(row) != 5:
            _fail("VOIP", f"message {n} must have 5 fields "
                          "(when, from, to, kind, text)")
    for n, row in enumerate(payload["RETAIL"]["items"]):
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            _fail("RETAIL", f"offer {n} must have 3 fields (store, offer, detail)")

    for n, leg in enumerate(payload["FLIGHTS"]["legs"]):
        absent = [k for k in FLIGHT_LEG_KEYS if k not in leg]
        if absent:
            _fail("FLIGHTS", f"leg {n} missing field(s): {', '.join(absent)}")
        if "status" in leg and not isinstance(leg["status"], str):
            _fail("FLIGHTS", f"leg {n}: status must be a string such as \"Confirmed\" or "
                             f"\"Changed Dec 1\", got {leg['status']!r}")

    for n, row in enumerate(payload["FIN_MOVES"]):
        if not isinstance(row[2], (str, list)):
            _fail("FIN_MOVES", f"row {n}: detail must be a string, or a list of up to "
                               f"{MAX_DETAIL_LINES} lines (what it was / account and "
                               "restrictions / breakdown and FX), got "
                               f"{type(row[2]).__name__}")
        if isinstance(row[2], list):
            if len(row[2]) > MAX_DETAIL_LINES:
                _fail("FIN_MOVES", f"row {n}: {len(row[2])} detail lines, maximum is "
                                   f"{MAX_DETAIL_LINES} — a fourth line is a paragraph, "
                                   "not a table cell")
            if not all(isinstance(x, str) for x in row[2]):
                _fail("FIN_MOVES", f"row {n}: every detail line must be a string")
        if not isinstance(row[3], (int, float)):
            _fail("FIN_MOVES", f"row {n}: amount must be a number, got {row[3]!r} — "
                               "bars cannot be drawn from a formatted string")
        if not isinstance(row[5], (int, float)):
            _fail("FIN_MOVES", f"row {n}: usd must be a number, got {row[5]!r} — every "
                               "movement needs its USD equivalent, because all money bars "
                               "share one USD axis")
        if row[4] == "USD" and abs(row[3] - row[5]) > 0.01:
            _fail("FIN_MOVES", f"row {n}: currency is USD but amount {row[3]} and usd "
                               f"{row[5]} disagree")
        if row[4] != "USD" and row[3] == row[5] and row[3] != 0:
            _fail("FIN_MOVES", f"row {n}: currency is {row[4]} but usd equals the raw "
                               f"amount ({row[3]}) — an unconverted figure would plot a "
                               "foreign charge at its face value on the USD axis")
    if len(payload["JOBS_TOP"]) > MAX_RANKED_LEADS:
        _fail("JOBS_TOP", f"{len(payload['JOBS_TOP'])} ranked leads, maximum is "
                          f"{MAX_RANKED_LEADS} — keep the best {MAX_RANKED_LEADS} by fit "
                          "and move the rest to JOBS_OTHER")
    for n, row in enumerate(payload["JOBS_TOP"]):
        if row[5] not in FIT_TIERS:
            _fail("JOBS_TOP", f"row {n}: fit must be one of {sorted(FIT_TIERS)}, got "
                              f"{row[5]!r} — the fit tier depends on the owner's "
                              "interests, so the run must decide it; the renderer cannot")

    for key, idx in (("MKT_ROWS", (3, 5, 7)), ("CRYPTO_ROWS", (2, 4, 6)),
                     ("FUNDS", (4, 6, 8)), ("STOCKS", (3, 5, 7))):
        for n, row in enumerate(payload[key]):
            for i in idx:
                if not isinstance(row[i], (int, float)):
                    _fail(key, f"row {n} field {i}: percentage must be a number, got {row[i]!r}")
    return payload


def load(path):
    """Read and validate a payload file."""
    with open(path, encoding="utf-8") as fh:
        try:
            payload = json.load(fh)
        except json.JSONDecodeError as ex:
            raise PayloadError(f"{path} is not valid JSON: {ex}") from None
    return validate(payload)
