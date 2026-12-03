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
from brief.prepaid import (StatusError, action_rows, last4, mask_numbers,  # noqa: E402
                           merge_actions, parse_status)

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
        for doc, fin, pre in ((f, "Deposits &amp; finances", "Prepaid lines (recarga)"),
                              (em, "Deposits &amp; finances", "Prepaid lines (recarga)"),
                              (tx, "DEPOSITS & FINANCES", "PREPAID LINES (RECARGA)")):
            between = doc[doc.index(fin):doc.index(pre)]
            for other in ("VoIP", "VOIP", "Upcoming travel", "UPCOMING TRAVEL", "USPS"):
                self.assertNotIn(other, between)

    def test_the_email_lists_only_lines_that_need_a_look(self):
        _, em, tx = render_all(payload(PREPAID=block()))
        self.assertIn("1 of 2 lines ok", em)
        self.assertNotIn("acme-1234", em.split("Prepaid lines (recarga)")[1].split("</table>")[0])
        self.assertIn("northwind-5678", em)

    def test_no_status_means_no_mention_only_the_total(self):
        b = block(); b.pop("report")
        f, em, tx = render_all(payload(PREPAID=b))
        for doc in (f, em, tx):
            self.assertNotIn("recarga daily status", doc)
            self.assertNotIn("recarga monthly status", doc)
            self.assertNotIn("Prepaid lines:", doc, "nothing reaches the action bar")
        self.assertIn("Prepaid lines spend YTD 2026: Acme Topups $51.00", tx)

    def test_absent_block_means_no_section(self):
        p = payload(); p.pop("PREPAID", None)
        f, em, tx = render_all(p)
        self.assertNotIn("Prepaid lines (recarga)", f + em)
        self.assertNotIn("PREPAID LINES", tx)

    def test_the_running_total_survives_text_shedding(self):
        from brief.render import TEXT_NEVER_SHED
        self.assertIn("PREPAID LINES", TEXT_NEVER_SHED)


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "brief", "prepaid", *args],
                              cwd=ROOT, capture_output=True, text=True)

    def test_carries_forward_and_adds_this_window(self):
        with tempfile.TemporaryDirectory() as d:
            prev = os.path.join(d, "prev.txt"); status = os.path.join(d, "status.json")
            out = os.path.join(d, "prepaid.json")
            open(prev, "w").write("...\n  Prepaid lines spend YTD 2026: Acme Topups $34.00\n")
            json.dump({"id": "EXAMPLE", "plaintextBody": STATUS}, open(status, "w"))
            r = self.run_cli("--status", status, "--previous", prev, "--today", "2026-03-03",
                             "--add", "Acme Topups=17.00", "-o", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            b = json.load(open(out))
            self.assertEqual(b["spend"]["rows"][0][:3], ["Acme Topups", 51.0, 17.0])
            self.assertEqual(b["report"]["severity"], "neg")
            validate(payload(PREPAID=b))

    def test_resets_on_1_january(self):
        with tempfile.TemporaryDirectory() as d:
            prev = os.path.join(d, "prev.txt"); out = os.path.join(d, "p.json")
            open(prev, "w").write("Prepaid lines spend YTD 2025: Acme Topups $400.00\n")
            r = self.run_cli("--previous", prev, "--today", "2026-01-01", "-o", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.load(open(out))["spend"]["rows"], [])

    def test_not_a_status_email_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "bad.txt"); open(bad, "w").write("hello")
            r = self.run_cli("--status", bad, "--today", "2026-03-03", "-o", os.path.join(d, "o.json"))
            self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
