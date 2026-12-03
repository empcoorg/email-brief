"""What the owner's telecommunications cost this year, vendor by vendor.

VoIP and SMS providers, telephony APIs, prepaid-recharge services and mobile
carriers each bill separately and in their own ways - a deposit receipt, a
"payment succeeded" notice with the amount in a PDF, a card receipt from a
payment processor, a carrier's recharge confirmation. The brief adds them up
in one section, "Telecommunications expense", directly after Prepaid lines.

The count works exactly like the prepaid-phone spend (see prepaid.py): a
LEDGER of charges carried in the brief's own text copy, on its own
"Telecom ledger <year>" line, so a charge seen twice - a receipt and a payment
notice for one payment, or the same receipt in two runs' windows - counts once.
A shared reference settles it; otherwise the same vendor, amount and day.
That makes re-passing a charge harmless, which is what lets a run backfill a
vendor's history once without double-counting it on the next run.

This is money OUT to telecom vendors. A recharge service's balance top-up is a
telecom expense here even though the Prepaid lines section shows it without
adding it: there the question is what reached the phone lines, here it is what
the owner paid. Same payment, two different questions - never added twice
within either section.
"""
import re as _re

from .prepaid import format_ledger, merge, parse_ledger, txn

LEDGER_PREFIX = "Telecom ledger"
WHAT = "telecom spend"
TITLE = "Telecommunications expense"


def parse_charge(spec):
    """A charge the run found: "date=…;usd=…;vendor=…;ref=…".

    `usd` is what was charged in US dollars; a charge billed in another
    currency is converted by the run, at the rate the receipt or the card
    statement gives, and may say so with amount= and currency=, which are
    accepted and not stored.

    >>> c = parse_charge("date=2026-03-02;usd=25.00;vendor=Example Voice;ref=MOCK-77")
    >>> (c["source"], c["usd"], c["ref"])
    ('Example Voice', 25.0, 'MOCK-77')
    """
    fields = {}
    for part in str(spec).split(";"):
        key, sep, value = part.partition("=")
        if sep:
            fields[key.strip().lower()] = value.strip()
    missing = [k for k in ("date", "usd", "vendor") if not fields.get(k)]
    if missing:
        raise ValueError(f"a charge needs {', '.join(missing)}=, got {spec!r}")
    usd = fields["usd"].replace("$", "").replace(",", "")
    return txn(fields["date"], usd, "", fields.get("ref", ""), "recharge", fields["vendor"])


def totals(ledger, year):
    """{vendor: USD} for this year's charges. A refund is a negative charge."""
    out = {}
    for t in ledger:
        if t["date"].startswith(str(year)):
            out[t["source"]] = round(out.get(t["source"], 0.0) + t["usd"], 2)
    return out


def carry(previous_text, charges, year):
    """(ledger, added): last brief's ledger with these charges merged in."""
    prev_year, ledger = parse_ledger(previous_text, LEDGER_PREFIX)
    if prev_year != str(year):
        ledger = []                       # 1 January: the count starts again
    charges = [c for c in charges if c["date"].startswith(str(year))]
    return merge(ledger, charges)


def line(year, ledger):
    """The machine-readable line the next run reads back."""
    return format_ledger(year, ledger, LEDGER_PREFIX)
