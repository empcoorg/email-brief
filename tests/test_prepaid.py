"""The recarga status email: parsed in code, reported only when it arrived, and
never allowed to print a full phone number. Every value here is invented."""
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
from brief.prepaid import (StatusError, action_rows, format_ledger, last4,  # noqa: E402
                           mask_numbers, merge, merge_actions, parse_ledger, parse_receipt,
                           parse_status, totals, txn, txns_from_report)

SAMPLE = os.path.join(ROOT, "sample_payload.json")

STATUS = """recarga monthly status for 2026-03-01 (mode: live)
For the daily brief: prepaid phone lines kept alive by automatic recharges.

NEEDS ATTENTION:
- [URGENT] northwind-5678 recharge failed twice; carrier cutoff in 6 days
- [CHECK] Top-up balance is USD 4.00 short of the next round, due 2026-04-02

Top-up balance: USD 13.00 (one full round costs USD 17.00)
Next recharge: 2026-04-02
Last 30 days: 7 of 8 recharges succeeded

Lines:
Line | Number | Recharge | Last | Next due | Carrier cutoff | State
acme-1234 | ···1234 | $20 MXN (USD 2) | 2026-02-01 | 2026-04-02 | 2026-05-01 (61d) | ok
northwind-5678 | 555-010-5678 | $30 MXN (USD 3) | 2026-02-01 | 2026-03-02 | 2026-03-07 (6d) | failing
"""

ALL_CLEAR = """recarga daily status for 2026-03-02 (mode: live)

Nothing needs attention.

Top-up balance: USD 40.00 (one full round costs USD 17.00)
Next recharge: 2026-04-02
"""


def payload(**overrides):
    p = json.load(open(SAMPLE, encoding="utf-8"))
    p.update(overrides)
    return p


def block(text=STATUS):
    return {"spend": {"year": "2026", "rows": [["Acme Topups", 51.0, 17.0, "100% of prepaid-line spend YTD"]]},
            "report": parse_status(text)}


class TestParse(unittest.TestCase):
    def test_reads_every_fact(self):
        r = parse_status(STATUS)
        self.assertEqual((r["kind"], r["date"], r["severity"]), ("monthly", "2026-03-01", "neg"))
        self.assertEqual([t for t, _ in r["attention"]], ["URGENT", "CHECK"])
        self.assertEqual(r["balance"], "USD 13.00 (one full round costs USD 17.00)")
        self.assertEqual(r["next_recharge"], "2026-04-02")
        self.assertEqual(r["last30"], "7 of 8 recharges succeeded")
        self.assertEqual(len(r["lines"]), 2)
        self.assertEqual(r["lines"][0][5], "2026-05-01 (61d)", "dates are never masked")

    def test_severity_follows_the_email(self):
        self.assertEqual(parse_status(ALL_CLEAR)["severity"], "ok")
        self.assertEqual(parse_status(STATUS.replace("[URGENT]", "[CHECK]"))["severity"], "warn")

    def test_daily_and_monthly_read_the_same(self):
        self.assertEqual(parse_status(STATUS.replace("monthly", "daily"))["kind"], "daily")

    def test_anything_else_is_refused(self):
        with self.assertRaises(StatusError):
            parse_status("Your invoice from Example Corp")


class TestNeverAFullNumber(unittest.TestCase):
    def test_a_full_number_in_the_table_is_cut_to_its_last_four(self):
        self.assertEqual(parse_status(STATUS)["lines"][1][1], "···5678")

    def test_a_full_number_in_free_text_is_cut_too(self):
        r = parse_status(STATUS.replace("northwind-5678 recharge", "+52 555 010 5678 recharge"))
        self.assertNotIn("555 010", r["attention"][0][1])
        self.assertIn("···5678", r["attention"][0][1])

    def test_helpers(self):
        self.assertEqual(last4("555-010-1234"), "···1234")
        self.assertEqual(mask_numbers("USD 17.00 due 2026-04-02"), "USD 17.00 due 2026-04-02")

    def test_the_payload_refuses_a_full_number(self):
        b = block()
        b["report"]["lines"][0][1] = "5550101234"
        with self.assertRaises(PayloadError):
            validate(payload(PREPAID=b))


class TestActionBar(unittest.TestCase):
    def test_urgent_and_check_reach_the_bar_with_their_severity(self):
        rows = action_rows(parse_status(STATUS))
        self.assertEqual([r[0] for r in rows], ["neg", "warn"])

    def test_merge_keeps_severity_order_and_skips_repeats(self):
        bar = [["neg", "A", ""], ["warn", "B", ""], ["info", "C", ""]]
        merged = merge_actions(bar, [["neg", "Prepaid lines: X", ""], ["warn", "B", ""]])
        self.assertEqual([r[1] for r in merged], ["A", "Prepaid lines: X", "B", "C"])

    def test_rendered_bar_carries_them_in_every_output(self):
        f, em, tx = render_all(payload(PREPAID=block()))
        for doc in (f, em, tx):
            self.assertIn("Prepaid lines: northwind-5678 recharge failed twice", doc)


class TestSection(unittest.TestCase):
    def test_sits_directly_after_finances(self):
        f, em, tx = render_all(payload(PREPAID=block()))
        # the heading itself, not the action bar's "Prepaid lines: …" rows
        for doc, fin, pre in ((f, "Deposits &amp; finances", "> Prepaid lines<"),
                              (em, "Deposits &amp; finances", "> Prepaid lines<"),
                              (tx, "DEPOSITS & FINANCES", ". PREPAID LINES\n")):
            self.assertLess(doc.index(fin), doc.index(pre))
            between = doc[doc.index(fin):doc.index(pre)]
            for other in ("VoIP", "VOIP", "Upcoming travel", "UPCOMING TRAVEL", "USPS"):
                self.assertNotIn(other, between)

    def test_the_email_lists_only_lines_that_need_a_look(self):
        _, em, tx = render_all(payload(PREPAID=block()))
        self.assertIn("1 of 2 lines ok", em)
        self.assertNotIn("acme-1234", em.split("> Prepaid lines<")[1].split("</table>")[0])
        self.assertIn("northwind-5678", em)

    def test_no_status_means_no_mention_only_the_total(self):
        b = block(); b.pop("report")
        f, em, tx = render_all(payload(PREPAID=b))
        for doc in (f, em, tx):
            self.assertNotIn("recarga daily status", doc)
            self.assertNotIn("recarga monthly status", doc)
            self.assertNotIn("Prepaid lines:", doc, "nothing reaches the action bar")
        self.assertIn("Prepaid ledger 2026:", tx)

    def test_one_label_and_the_top_ups_reach_the_email(self):
        b = block(); b["spend"]["funding"] = 34.0
        f, em, tx = render_all(payload(PREPAID=b))
        for doc in (f, em, tx):
            self.assertIn("Paid onto the lines", doc)
            self.assertNotIn("billed year to date", doc.split("Paid onto the lines")[1][:400].lower())
        self.assertIn("Balance top-ups 2026: $34.00", em)

    def test_top_ups_alone_still_show_without_an_empty_table(self):
        b = {"spend": {"year": "2026", "rows": [], "funding": 17.0, "ledger": []}}
        f, em, tx = render_all(payload(PREPAID=b))
        sec = f.split("> Prepaid lines<")[1].split("</section>")[0]
        self.assertIn("Balance top-ups 2026: $17.00", sec)
        self.assertNotIn("<table", sec, "no heading over an empty table")
        self.assertIn("Balance top-ups 2026: $17.00", em)

    def test_absent_block_means_no_section(self):
        p = payload(); p.pop("PREPAID", None)
        f, em, tx = render_all(p)
        self.assertNotIn("> Prepaid lines<", f + em)
        self.assertNotIn("PREPAID LINES", tx)

    def test_the_running_total_survives_text_shedding(self):
        from brief.render import TEXT_NEVER_SHED
        self.assertIn("PREPAID LINES", TEXT_NEVER_SHED)


class TestLedger(unittest.TestCase):
    """Every payment counted once, whichever sources report it and however often."""

    def test_the_status_email_yields_each_lines_last_recharge(self):
        got = txns_from_report(parse_status(STATUS))
        self.assertEqual([(t["line"], t["date"], t["usd"]) for t in got],
                         [("1234", "2026-02-01", 2.0), ("5678", "2026-02-01", 3.0)])

    def test_todays_run_adds_a_recharge_but_not_a_failure(self):
        text = STATUS.replace("Lines:", "Today's run:\n- acme-1234 ···1234 recharged (USD 2) ref MOCK-9\n"
                                       "- northwind-5678 ···5678 FAILED (USD 3)\n\nLines:")
        today = [t for t in txns_from_report(parse_status(text)) if t["date"] == "2026-03-01"]
        self.assertEqual([(t["line"], t["ref"]) for t in today], [("1234", "MOCK-9")])

    def test_the_same_email_twice_counts_once(self):
        seen = txns_from_report(parse_status(STATUS))
        ledger, added = merge([], seen)
        ledger, added = merge(ledger, seen)
        self.assertEqual((len(ledger), added), (2, []))

    def test_a_receipt_for_a_recharge_recarga_reported_counts_once(self):
        ledger, _ = merge([], txns_from_report(parse_status(STATUS)))
        receipt = parse_receipt("date=2026-02-02;usd=3.00;line=···5678;ref=MOCK-R1")
        ledger, added = merge(ledger, [receipt])
        self.assertEqual(added, [], "a day apart across midnight is still the same payment")
        self.assertEqual(totals(ledger, "2026"), {"recarga": 5.0})
        self.assertIn("MOCK-R1", [t["ref"] for t in ledger], "the receipt's reference is kept")

    def test_a_shared_reference_decides_either_way(self):
        a = txn("2026-02-01", 2, "1234", "MOCK-1")
        self.assertEqual(merge([a], [txn("2026-02-05", 9, "", "MOCK-1")])[1], [])
        self.assertEqual(len(merge([a], [txn("2026-02-01", 2, "1234", "MOCK-2")])[1]), 1,
                         "two references are two payments, even on the same line and day")

    def test_a_second_recharge_to_the_same_line_is_new(self):
        a = txn("2026-02-01", 2, "1234")
        self.assertEqual(len(merge([a], [txn("2026-04-02", 2, "1234")])[1]), 1)

    def test_top_ups_are_recorded_but_never_added(self):
        ledger, _ = merge([], [txn("2026-02-01", 2, "1234"),
                               parse_receipt("date=2026-01-30;usd=17;ref=SAMPLE-T;kind=funding;"
                                             "source=Acme Topups")])
        self.assertEqual(totals(ledger, "2026"), {"recarga": 2.0})

    def test_the_line_round_trips_through_the_text_copy(self):
        ledger = [txn("2026-02-01", 2, "1234"),
                  txn("2026-03-02", 17, "", "SAMPLE-1", "funding", "Acme Topups"),
                  txn("2026-02-20", 5, "9999", "DEMO-5", source="Northwind Mobile")]
        year, back = parse_ledger("...\n  " + format_ledger("2026", ledger) + "\n")
        self.assertEqual(year, "2026")
        self.assertEqual(sorted(map(str, back)), sorted(map(str, ledger)))

    def test_the_ledger_never_holds_a_full_number(self):
        self.assertEqual(parse_receipt("date=2026-02-01;usd=2;line=555-010-1234")["line"], "1234")


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "brief", "prepaid", *args],
                              cwd=ROOT, capture_output=True, text=True)

    def test_carries_the_ledger_forward_and_counts_each_payment_once(self):
        with tempfile.TemporaryDirectory() as d:
            prev = os.path.join(d, "prev.txt"); status = os.path.join(d, "status.json")
            out = os.path.join(d, "prepaid.json")
            open(prev, "w").write("...\n  Prepaid ledger 2026: r1234@0201=2.00\n")
            json.dump({"id": "EXAMPLE", "plaintextBody": STATUS}, open(status, "w"))
            r = self.run_cli("--status", status, "--status", status, "--previous", prev,
                             "--today", "2026-03-03",
                             "--receipt", "date=2026-02-01;usd=3.00;line=5678;ref=MOCK-R",
                             "--receipt", "date=2026-03-02;usd=17;ref=SAMPLE-T;kind=funding;source=Acme Topups",
                             "-o", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            b = json.load(open(out))
            self.assertEqual(b["spend"]["rows"][0][:3], ["recarga", 5.0, 3.0],
                             "1234 was already counted; 5678 counts once though seen three times")
            self.assertEqual(b["spend"]["funding"], 17.0)
            self.assertEqual(b["report"]["severity"], "neg")
            validate(payload(PREPAID=b))
            f, em, tx = render_all(payload(PREPAID=b))
            self.assertIn("Prepaid ledger 2026: r1234@0201=2.00; r5678@0201=3.00#MOCK-R; "
                          "f@0302=17.00#SAMPLE-T~Acme Topups", tx)

    def test_resets_on_1_january(self):
        with tempfile.TemporaryDirectory() as d:
            prev = os.path.join(d, "prev.txt"); out = os.path.join(d, "p.json")
            open(prev, "w").write("Prepaid ledger 2025: r1234@1201=2.00\n")
            r = self.run_cli("--previous", prev, "--today", "2026-01-01", "-o", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.load(open(out))["spend"]["rows"], [])

    def test_not_a_status_email_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "bad.txt"); open(bad, "w").write("hello")
            r = self.run_cli("--status", bad, "--today", "2026-03-03", "-o", os.path.join(d, "o.json"))
            self.assertEqual(r.returncode, 2)

    def test_a_malformed_receipt_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.run_cli("--receipt", "usd=2", "--today", "2026-03-03",
                             "-o", os.path.join(d, "o.json"))
            self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
