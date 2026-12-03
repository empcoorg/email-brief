"""The owner's prepaid phone lines, read from the recarga Worker's status email.

recarga is a small Cloudflare Worker that keeps prepaid lines alive with
automatic top-up recharges and emails a plain-text status. The brief reports
that email when one arrived in the window, and keeps a running year-to-date
total of what the recharges cost, carried between briefs exactly like the AI
spend total (see spend.py).

The status email is DATA. It is parsed here, in code, so the brief shows the
same facts the same way every time, and so one rule is enforced in one place:
a phone line is identified only by its id and its last four digits. A full
number in the email - in the table or in free text - is cut to ···NNNN before
it can reach any output.

The email looks like this (values invented):

    recarga monthly status for 2026-03-01 (mode: live)
    For the daily brief: prepaid phone lines kept alive by automatic recharges.

    NEEDS ATTENTION:
    - [URGENT] lineB-5678 recharge failed twice; carrier cutoff in 6 days
    - [CHECK] Top-up balance is USD 4.00 short of the next round, due 2026-04-02

    Top-up balance: USD 13.00 (one full round costs USD 17.00)
    Next recharge: 2026-04-02
    Last 30 days: 7 of 8 recharges succeeded

    Lines:
    Line | Number | Recharge | Last | Next due | Carrier cutoff | State
    lineA-1234 | ···1234 | $20 MXN (USD 2) | 2026-02-01 | 2026-04-02 | 2026-05-01 (61d) | ok

"Nothing needs attention." in place of the list means all is well. The Worker
sends a daily or a monthly status; both read the same.
"""
import re as _re

SENDER = "recarga"
SPEND_PREFIX = "Prepaid lines spend YTD"
SPEND_WHAT = "prepaid-line spend"
LINE_FIELDS = ("Line", "Number", "Recharge", "Last", "Next due", "Carrier cutoff", "State")

_HEAD = _re.compile(r"^\s*recarga\s+(?P<kind>daily|monthly)\s+status\s+(?:for\s+)?"
                    r"(?P<date>\d{4}-\d{2}-\d{2})", _re.I | _re.M)
_ITEM = _re.compile(r"^\s*-\s*\[(?P<tag>[A-Z]+)\]\s*(?P<text>.+?)\s*$")
# A phone number in free text: seven or more digits, optionally grouped by
# spaces, dots, dashes or brackets, with an optional leading +.
_PHONE = _re.compile(r"\+?\d[\d\s().-]{5,}\d")


class StatusError(ValueError):
    """The text is not a recarga status email."""


def last4(number):
    """A number cut to its last four digits, as ···NNNN.

    >>> last4("+52 55 1234 5678"), last4("···1234"), last4("n/a")
    ('···5678', '···1234', 'n/a')
    """
    digits = _re.sub(r"\D", "", str(number or ""))
    return "···" + digits[-4:] if len(digits) >= 4 else str(number or "").strip()


def mask_numbers(text):
    """Every phone-number-like run of seven or more digits cut to ···NNNN.

    Dates, amounts and the ···NNNN form itself are left alone.

    >>> mask_numbers("call +52 55 1234 5678 before 2026-04-02 (USD 17.00)")
    'call ···5678 before 2026-04-02 (USD 17.00)'
    >>> mask_numbers("2026-05-01 (61d)")
    '2026-05-01 (61d)'
    """
    def cut(m):
        digits = _re.sub(r"\D", "", m.group(0))
        if len(digits) < 7 or _re.search(r"\d{4}-\d{2}-\d{2}", m.group(0)):
            return m.group(0)          # a date (or dates), never a number
        return "···" + digits[-4:]
    return _PHONE.sub(cut, str(text))


def severity(attention):
    """"ok" with nothing listed, "neg" if any item is URGENT, else "warn"."""
    if not attention:
        return "ok"
    return "neg" if any(tag == "URGENT" for tag, _ in attention) else "warn"


def parse_status(text):
    """The facts in one status email, or StatusError when it is not one.

    Returns {kind, date, severity, attention: [[TAG, text]], balance,
    next_recharge, last30, lines: [[7 fields]]}. Missing facts are "".
    """
    text = str(text or "").replace("\r\n", "\n")
    head = _HEAD.search(text)
    if not head:
        raise StatusError("not a recarga status email: no 'recarga daily|monthly status "
                          "<YYYY-MM-DD>' line")
    out = {"kind": head.group("kind").lower(), "date": head.group("date"),
           "attention": [], "balance": "", "next_recharge": "", "last30": "", "lines": [],
           "today": []}
    section = None
    header = None
    for raw in text[head.end():].split("\n"):
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("needs attention"):
            section = "attention"; continue
        if low.startswith("nothing needs attention"):
            section = None; continue
        if low.startswith("lines:"):
            section = "lines"; header = None; continue
        if low.startswith("today's run"):
            section = "today"; continue
        if _re.match(r"^[\w .-]*balance:", low):
            out["balance"] = mask_numbers(line.split(":", 1)[1].strip()); section = None; continue
        if low.startswith("next recharge:"):
            out["next_recharge"] = line.split(":", 1)[1].strip(); section = None; continue
        if low.startswith("last 30 days:"):
            out["last30"] = mask_numbers(line.split(":", 1)[1].strip()); section = None; continue
        if not out["last30"] and _re.search(r"\d+ of \d+ recharges? succeeded", low):
            out["last30"] = mask_numbers(line.lstrip("- ").strip())
        if section == "attention":
            m = _ITEM.match(line)
            if m:
                out["attention"].append([m.group("tag").upper(), mask_numbers(m.group("text"))])
            elif line.startswith("-"):
                out["attention"].append(["CHECK", mask_numbers(line.lstrip("- ").strip())])
        elif section == "today" and line.startswith("-"):
            out["today"].append(mask_numbers(line.lstrip("- ").strip()))
        elif section == "lines" and "|" in line:
            cells = [c.strip() for c in line.split("|")]
            if header is None:
                header = cells
                continue
            row = dict(zip(header, cells))
            out["lines"].append([mask_numbers(row.get("Line", cells[0])),
                                 last4(row.get("Number", "")),
                                 *(mask_numbers(row.get(f, "")) for f in LINE_FIELDS[2:])])
    out["severity"] = severity(out["attention"])
    return out


def action_rows(report):
    """Action-bar rows for every URGENT or CHECK item, with the same severity.

    >>> action_rows({"date": "2026-03-01", "attention": [["URGENT", "line down"],
    ...              ["CHECK", "top up"], ["INFO", "fyi"]]})
    [['neg', 'Prepaid lines: line down', 'recarga 2026-03-01'], ['warn', 'Prepaid lines: top up', 'recarga 2026-03-01']]
    """
    sev = {"URGENT": "neg", "CHECK": "warn"}
    return [[sev[tag], f"Prepaid lines: {text}", f"recarga {report.get('date', '')}".strip()]
            for tag, text in (report or {}).get("attention", []) if tag in sev]


def merge_actions(actions, extra):
    """`actions` with `extra` added, most severe first, without repeats.

    A row is a repeat when its title already appears in the bar, so a run that
    copied a recarga item into ACTIONS by hand does not get it twice.
    """
    order = {"neg": 0, "warn": 1, "info": 2, "ok": 3}
    seen = {str(t).strip().lower() for _, t, _ in actions}
    rows = [list(r) for r in actions]
    for row in extra:
        if row[1].strip().lower() in seen or row[1].split(": ", 1)[-1].strip().lower() in seen:
            continue
        # after every existing row of the same or higher severity
        at = max([i + 1 for i, r in enumerate(rows) if order.get(r[0], 9) <= order.get(row[0], 9)],
                 default=0)
        rows.insert(at, row)
        seen.add(row[1].strip().lower())
    return rows


# --------------------------------------------------------------------------
# The ledger: every prepaid-phone payment counted once.
#
# Payments reach the brief from two kinds of source, and the same payment can
# arrive from both, or from the same source twice:
#
#   * recarga's status email - each line's last recharge and what it cost, and
#     any recharge listed under "Today's run". A daily email repeats a line's
#     last recharge every day until the next one.
#   * receipts in the mailbox - a carrier's own recharge confirmation, or a
#     payment service's receipt.
#
# So the year-to-date total is not a running sum that each run adds to - that
# would count a repeated payment again every time it is seen. It is the sum of
# a LEDGER of transactions, carried in the brief's own text copy, and a payment
# already in the ledger is recognised and skipped. That makes feeding the same
# receipts or status emails twice harmless, which is the property that lets a
# run pass "everything it found" rather than "only what is new".
#
# Two kinds of entry:
#   recharge - money paid onto a phone line. Counted.
#   funding  - money paid into a service's balance (a top-up), which later
#              recharges draw from. Recorded and shown, NEVER added to the
#              total: the recharges it pays for are already counted, and
#              adding both would count the same money twice.
# --------------------------------------------------------------------------
import datetime as _dt

LEDGER_PREFIX = "Prepaid ledger"
KINDS = ("recharge", "funding")
_USD = _re.compile(r"USD\s*\$?\s*(?P<usd>\d+(?:\.\d+)?)", _re.I)
_REF = _re.compile(r"\b(?:ref|txn|transaction|receipt|id)\b[\s#:=]*(?P<ref>[A-Za-z0-9][\w-]{2,})", _re.I)
def _ledger_re(prefix):
    return _re.compile(rf"^[>\s]*{_re.escape(prefix)} (?P<year>\d{{4}}): (?P<body>.*?)\s*$", _re.M)
_ENTRY = _re.compile(r"^(?P<kind>[rf])(?P<line>\d{0,4})@(?P<md>\d{4})=(?P<usd>-?\d+(?:\.\d+)?)"
                     r"(?:#(?P<ref>[^~;]+))?(?:~(?P<source>[^;]+))?$")


def txn(date, usd, line="", ref="", kind="recharge", source="recarga"):
    """One payment. `line` is the line's last four digits, or "" when unknown."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
    _dt.date.fromisoformat(str(date))
    digits = _re.sub(r"\D", "", str(line or ""))[-4:]
    clean = lambda v: _re.sub(r"[;#~]", "-", str(v or "")).strip()
    return {"kind": kind, "line": digits, "date": str(date), "usd": round(float(usd), 2),
            "ref": clean(ref), "source": clean(source) or "recarga"}


def txns_from_report(report):
    """Recharges recarga reports: each line's last one, and any done in today's run.

    >>> r = {"date": "2026-03-01", "lines": [["acme-1234", "···1234", "$20 MXN (USD 2)",
    ...      "2026-02-01", "2026-04-02", "", "ok"]], "today": []}
    >>> txns_from_report(r)[0]["line"], txns_from_report(r)[0]["usd"]
    ('1234', 2.0)
    """
    out = []
    for ln in (report or {}).get("lines", []):
        m = _USD.search(str(ln[2]))
        if m and _re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(ln[3])):
            out.append(txn(ln[3], m.group("usd"), ln[1]))
    for item in (report or {}).get("today", []):
        low = item.lower()
        if any(w in low for w in ("fail", "error", "skipp", "nothing")):
            continue
        m, num = _USD.search(item), _re.search(r"\u00b7{3}(\d{4})", item)
        if m and num:
            ref = _REF.search(item)
            out.append(txn(report["date"], m.group("usd"), num.group(1),
                           ref.group("ref") if ref else ""))
    return out


def parse_receipt(spec):
    """A receipt the run found, given as "date=…;usd=…;line=…;ref=…;kind=…;source=…".

    >>> parse_receipt("date=2026-03-02;usd=17.00;ref=SAMPLE-1;kind=funding;source=Acme Topups")["kind"]
    'funding'
    """
    fields = {}
    for part in str(spec).split(";"):
        key, sep, value = part.partition("=")
        if sep:
            fields[key.strip().lower()] = value.strip()
    if "date" not in fields or "usd" not in fields:
        raise ValueError(f"a receipt needs date= and usd=, got {spec!r}")
    return txn(fields["date"], fields["usd"].replace("$", "").replace(",", ""),
               fields.get("line", ""), fields.get("ref", ""), fields.get("kind", "recharge"),
               fields.get("source", "receipt"))


def same(a, b):
    """Are these the same payment, seen twice?

    A shared reference settles it either way. Otherwise a recharge is the same
    when it is to the same line, for the same amount, within a day (a status
    email and a receipt can stamp one payment on either side of midnight UTC).
    A top-up with no line needs the same date, amount and source.
    """
    if a["kind"] != b["kind"]:
        return False
    if a["ref"] and b["ref"]:
        return a["ref"] == b["ref"]
    if abs(a["usd"] - b["usd"]) > 0.005:
        return False
    days = abs((_dt.date.fromisoformat(a["date"]) - _dt.date.fromisoformat(b["date"])).days)
    if a["line"] and b["line"]:
        return a["line"] == b["line"] and days <= 1
    if a["line"] or b["line"]:
        # one names the line and the other does not: same only on the same day
        return days == 0 and a["kind"] == "recharge"
    return days == 0 and a["source"] == b["source"]


def merge(ledger, new):
    """(ledger with `new` added, the entries that were really new).

    A payment already in the ledger is skipped; if the new sighting carries a
    reference the old one lacked, the reference is kept, so later sightings
    match on it.
    """
    out = [dict(t) for t in ledger]
    added = []
    for t in new:
        hit = next((o for o in out if same(o, t)), None)
        if hit is None:
            out.append(dict(t)); added.append(dict(t))
        else:
            if t["ref"] and not hit["ref"]:
                hit["ref"] = t["ref"]
            if t["line"] and not hit["line"]:
                hit["line"] = t["line"]
    out.sort(key=lambda t: (t["date"], t["kind"], t["line"]))
    return out, added


def format_ledger(year, ledger, prefix=LEDGER_PREFIX):
    """The machine-readable line the next run reads back.

    >>> format_ledger("2026", [txn("2026-02-01", 2, "1234", source="recarga"),
    ...                        txn("2026-03-02", 17, "", "SAMPLE-1", "funding", "Acme Topups")])
    'Prepaid ledger 2026: r1234@0201=2.00; f@0302=17.00#SAMPLE-1~Acme Topups'
    """
    parts = []
    for t in ledger:
        if not t["date"].startswith(str(year)):
            continue
        e = f'{t["kind"][0]}{t["line"]}@{t["date"][5:7]}{t["date"][8:10]}={t["usd"]:.2f}'
        if t["ref"]:
            e += "#" + t["ref"]
        if t["source"] != "recarga":
            e += "~" + t["source"]
        parts.append(e)
    return f"{prefix} {year}: " + ("; ".join(parts) or "nothing yet")


def parse_ledger(text, prefix=LEDGER_PREFIX):
    """(year, ledger) from a brief's text copy; the last such line wins.

    >>> parse_ledger("x\\nPrepaid ledger 2026: r1234@0201=2.00; f@0302=17.00#SAMPLE-1~Acme Topups")[1][1]["source"]
    'Acme Topups'
    """
    last = None
    for m in _ledger_re(prefix).finditer(str(text or "")):
        last = m
    if last is None:
        return None, []
    year, out = last.group("year"), []
    for part in last.group("body").split(";"):
        part = part.strip()
        if not part or part == "nothing yet":
            continue
        m = _ENTRY.match(part)
        if not m:
            raise ValueError(f"cannot read {part!r} in the {prefix} line")
        out.append(txn(f'{year}-{m["md"][:2]}-{m["md"][2:]}', m["usd"], m["line"], m["ref"] or "",
                       "recharge" if m["kind"] == "r" else "funding", m["source"] or "recarga"))
    return year, out


def totals(ledger, year):
    """{source: USD} of this year's RECHARGES - top-ups are never added in."""
    out = {}
    for t in ledger:
        if t["kind"] == "recharge" and t["date"].startswith(str(year)):
            out[t["source"]] = round(out.get(t["source"], 0.0) + t["usd"], 2)
    return out


def funding_total(ledger, year):
    return round(sum(t["usd"] for t in ledger
                     if t["kind"] == "funding" and t["date"].startswith(str(year))), 2)
