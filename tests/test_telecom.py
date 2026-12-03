"""Telecommunications expense: every telecom charge counted once, year to date.
Every value here is invented."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from brief import render_all  # noqa: E402
from brief.model import PayloadError, validate  # noqa: E402
from brief.telecom import carry, line, parse_charge, totals  # noqa: E402

SAMPLE = os.path.join(ROOT, "sample_payload.json")


def payload(**overrides):
    p = json.load(open(SAMPLE, encoding="utf-8"))
    p.update(overrides)
    return p


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "brief", "telecom", *args],
                          cwd=ROOT, capture_output=True, text=True)


class TestLedger(unittest.TestCase):
    def test_a_charge_passed_twice_counts_once(self):
        c = parse_charge("date=2026-02-01;usd=20;vendor=Example Voice;ref=MOCK-1")
        ledger, added = carry("", [c, c], "2026")
        self.assertEqual((len(ledger), len(added)), (1, 1))
        ledger, added = carry(line("2026", ledger), [c], "2026")
        self.assertEqual(added, [], "yesterday's brief already counted it")

    def test_a_notice_and_a_receipt_for_one_payment_count_once(self):
        notice = parse_charge("date=2026-02-01;usd=20;vendor=Example Voice")
        receipt = parse_charge("date=2026-02-01;usd=20.00;vendor=Example Voice;ref=MOCK-2")
        ledger, _ = carry("", [notice, receipt], "2026")
        self.assertEqual(totals(ledger, "2026"), {"Example Voice": 20.0})
        self.assertEqual(ledger[0]["ref"], "MOCK-2", "the reference is kept")

    def test_two_payments_of_one_amount_on_different_days_are_two(self):
        a = parse_charge("date=2026-02-01;usd=20;vendor=Example Voice")
        b = parse_charge("date=2026-02-09;usd=20;vendor=Example Voice")
        self.assertEqual(len(carry("", [a, b], "2026")[0]), 2)

    def test_a_refund_is_a_negative_charge_and_round_trips(self):
        r = parse_charge("date=2026-02-03;usd=-2.50;vendor=Example Voice;ref=MOCK-R")
        ledger, _ = carry("", [parse_charge("date=2026-02-01;usd=20;vendor=Example Voice"), r], "2026")
        self.assertEqual(totals(ledger, "2026"), {"Example Voice": 17.5})
        again, _ = carry(line("2026", ledger), [], "2026")
        self.assertEqual(totals(again, "2026"), {"Example Voice": 17.5})

    def test_resets_on_1_january(self):
        old = line("2025", carry("", [parse_charge("date=2025-12-30;usd=9;vendor=X")], "2025")[0])
        self.assertEqual(carry(old, [], "2026")[0], [])

    def test_a_charge_needs_date_amount_and_vendor(self):
        for bad in ("usd=2;vendor=X", "date=2026-02-01;vendor=X", "date=2026-02-01;usd=2"):
            with self.assertRaises(ValueError):
                parse_charge(bad)


class TestSection(unittest.TestCase):
    def test_sits_directly_after_prepaid_lines(self):
        f, em, tx = render_all(payload())
        for doc, before, here in ((f, "> Prepaid lines<", "Telecommunications expense"),
                                  (em, "> Prepaid lines<", "Telecommunications expense"),
                                  (tx, ". PREPAID LINES\n", "TELECOMMUNICATIONS EXPENSE")):
            self.assertLess(doc.index(before), doc.index(here))
            between = doc[doc.index(before):doc.index(here)]
            for other in ("VoIP", "VOIP", "USPS"):
                self.assertNotIn(other, between)

    def test_every_output_carries_the_totals_and_the_ledger_line(self):
        f, em, tx = render_all(payload())
        total = sum(r[1] for r in payload()["TELECOM"]["rows"])
        for doc in (f, em, tx):
            self.assertIn(f"${total:,.2f}", doc)
        self.assertIn("Telecom ledger 2026:", tx)

    def test_no_charges_means_no_section(self):
        p = payload(); p.pop("TELECOM")
        f, em, tx = render_all(p)
        self.assertNotIn("Telecommunications expense", f + em)
        self.assertNotIn("TELECOMMUNICATIONS EXPENSE", tx)

    def test_the_text_copy_never_sheds_it(self):
        from brief.render import TEXT_NEVER_SHED
        self.assertIn("TELECOMMUNICATIONS EXPENSE", TEXT_NEVER_SHED)

    def test_the_payload_refuses_a_malformed_block(self):
        with self.assertRaises(PayloadError):
            validate(payload(TELECOM={"year": "26", "rows": []}))


class TestCli(unittest.TestCase):
    def test_backfill_then_a_window_counts_each_charge_once(self):
        with tempfile.TemporaryDirectory() as d:
            out, prev = os.path.join(d, "t.json"), os.path.join(d, "prev.txt")
            backfill = ["date=2026-02-01;usd=20;vendor=Northwind Voice API;ref=MOCK-1",
                        "date=2026-02-14;usd=50;vendor=Northwind Voice API;ref=MOCK-2",
                        "date=2026-03-01;usd=25;vendor=Acme Topups;ref=SAMPLE-1"]
            r = run_cli("--today", "2026-03-02", *sum((["--charge", c] for c in backfill), []), "-o", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            b = json.load(open(out))
            open(prev, "w").write("...\n  " + line(b["year"], b["ledger"]) + "\n")
            # next run: the window overlaps the backfill by an hour - re-seen, not re-counted
            r = run_cli("--today", "2026-03-03", "--previous", prev, "--charge", backfill[2],
                        "--charge", "date=2026-03-03;usd=25;vendor=Acme Topups;ref=SAMPLE-2", "-o", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            b = json.load(open(out))
            got = {row[0]: row[1:3] for row in b["rows"]}
            self.assertEqual(got, {"Northwind Voice API": [70.0, 0.0], "Acme Topups": [50.0, 25.0]})
            validate(payload(TELECOM=b))

    def test_a_malformed_charge_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            r = run_cli("--today", "2026-03-03", "--charge", "usd=2", "-o", os.path.join(d, "o.json"))
            self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
