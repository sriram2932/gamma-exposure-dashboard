import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from gamma_dashboard import report
from gamma_dashboard.cli import main
from gamma_dashboard.model import Chain, Contract, chain_warnings, load_chain

DATA = Path(__file__).resolve().parent.parent / "data"


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class TestLoad(unittest.TestCase):
    def test_json_and_csv_agree(self):
        a = load_chain(DATA / "sample_chain.json")
        b = load_chain(DATA / "sample_chain.csv")
        self.assertEqual(a.underlying, b.underlying)
        self.assertEqual(a.spot, b.spot)
        self.assertEqual(a.rate_pct, b.rate_pct)
        self.assertEqual(a.contracts, b.contracts)

    def test_sample_shape(self):
        chain = load_chain(DATA / "sample_chain.json")
        self.assertEqual(len(chain.contracts), 36)
        self.assertEqual(chain.expiries, [7, 35])
        self.assertEqual(len(chain.strikes), 9)

    def test_bad_suffix_raises(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
            f.write("hello")
            f.flush()
            with self.assertRaises(ValueError):
                load_chain(f.name)

    def test_duplicate_contract_raises(self):
        payload = {"spot": 100, "contracts": [
            {"strike": 100, "option_type": "call", "expiry_days": 30,
             "open_interest": 10, "iv_pct": 20},
            {"strike": 100, "option_type": "call", "expiry_days": 30,
             "open_interest": 5, "iv_pct": 20},
        ]}
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(payload, f)
            f.flush()
            with self.assertRaises(ValueError):
                load_chain(f.name)

    def test_csv_without_spot_raises(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv") as f:
            f.write("strike,option_type,expiry_days,open_interest,iv_pct\n"
                    "100,call,30,10,20\n")
            f.flush()
            with self.assertRaises(ValueError):
                load_chain(f.name)

    def test_warnings(self):
        chain = Chain("Tiny", 100.0, 4.0, [
            Contract(100, "call", 1, 0, 150.0),
            Contract(200, "put", 1, 10, 20.0),
        ])
        text = " ".join(chain_warnings(chain))
        self.assertIn("zero open interest", text)
        self.assertIn("above 100%", text)
        self.assertIn("within a day", text)
        self.assertIn("30% from spot", text)
        self.assertIn("only one expiry", text)

    def test_sample_has_no_warnings(self):
        self.assertEqual(chain_warnings(load_chain(DATA / "sample_chain.json")),
                         [])


class TestReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chain = load_chain(DATA / "sample_chain.json")

    def test_money_format(self):
        self.assertEqual(report.money(1_940_000_000), "$1.94bn")
        self.assertEqual(report.money(-270_100_000), "-$270.1m")
        self.assertEqual(report.money(500), "$500")

    def test_summary_text_has_headlines_and_assumption(self):
        text = report.summary_text(self.chain)
        self.assertIn("short gamma", text)
        self.assertIn("Gamma flip: 5,033.2", text)
        self.assertIn("assumption, not a fact", text)

    def test_strikes_formats(self):
        self.assertIn("Call wall", report.summary_text(self.chain))
        md = report.strikes_markdown(self.chain)
        self.assertIn("| 5,100 |", md)
        rows = report.strikes_rows(self.chain)
        self.assertEqual(len(rows), 9)
        self.assertIn("strike,call_oi", report.to_csv(rows))
        parsed = json.loads(report.to_json(rows))
        self.assertEqual(parsed[0]["strike"], 4600)

    def test_ascii_chart(self):
        text = report.ascii_chart(self.chain)
        self.assertIn("5,000", text)
        self.assertIn("|", text)

    def test_svg_chart_standalone(self):
        svg = report.svg_chart(self.chain)
        self.assertTrue(svg.startswith("<svg"))
        self.assertNotIn("http://", svg.replace(
            "http://www.w3.org/2000/svg", ""))
        self.assertIn("sample data", svg)

    def test_html_dashboard_standalone(self):
        page = report.html_dashboard(self.chain)
        self.assertIn("<!DOCTYPE html>", page)
        self.assertIn("short gamma", page)
        self.assertIn("<svg", page)
        self.assertNotIn("<script", page)
        self.assertNotIn("https://", page)

    def test_no_long_dashes_in_reports(self):
        for text in (report.summary_text(self.chain),
                     report.strikes_text(self.chain),
                     report.strikes_markdown(self.chain),
                     report.profile_text(self.chain),
                     report.ascii_chart(self.chain),
                     report.html_dashboard(self.chain)):
            self.assertNotIn("\u2014", text)
            self.assertNotIn("\u2013", text)


class TestCli(unittest.TestCase):
    def test_summary(self):
        code, out, _ = run_cli(["summary"])
        self.assertEqual(code, 0)
        self.assertIn("Net GEX", out)

    def test_summary_json(self):
        code, out, _ = run_cli(["summary", "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["regime"], "short gamma")

    def test_strikes_csv_file(self):
        code, out, _ = run_cli(
            ["--file", str(DATA / "sample_chain.csv"),
             "strikes", "--format", "csv"])
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), 10)

    def test_profile(self):
        code, out, _ = run_cli(["profile"])
        self.assertEqual(code, 0)
        self.assertIn("Gamma flip: 5,033.2", out)

    def test_spot_override_changes_regime(self):
        code, out, _ = run_cli(["--spot", "5300", "summary"])
        self.assertEqual(code, 0)
        self.assertIn("long gamma", out)

    def test_bad_spot_exit_2(self):
        code, _, err = run_cli(["--spot", "-5", "summary"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)

    def test_missing_file_exit_2(self):
        code, _, _ = run_cli(["--file", "nope.json", "summary"])
        self.assertEqual(code, 2)

    def test_validate_clean(self):
        code, out, _ = run_cli(["validate"])
        self.assertEqual(code, 0)
        self.assertIn("no warnings", out)

    def test_chart_and_dashboard_write_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            svg = Path(tmp) / "chart.svg"
            code, out, _ = run_cli(
                ["chart", "--format", "svg", "--out", str(svg)])
            self.assertEqual(code, 0)
            self.assertTrue(svg.read_text().startswith("<svg"))
            page = Path(tmp) / "dash.html"
            code, out, _ = run_cli(["dashboard", "--out", str(page)])
            self.assertEqual(code, 0)
            self.assertIn("gamma exposure", page.read_text())


if __name__ == "__main__":
    unittest.main()
