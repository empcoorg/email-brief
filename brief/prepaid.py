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
           "attention": [], "balance": "", "next_recharge": "", "last30": "", "lines": []}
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
