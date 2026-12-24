"""Command line: summary, strikes, profile, chart, dashboard, validate."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import exposure, report
from .model import chain_warnings, load_chain

DEFAULT_FILE = Path(__file__).resolve().parent.parent / "data" / "sample_chain.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gamma-exposure-dashboard",
        description="Dealer gamma exposure by strike from a sample options "
        "chain. Learning model, sample data, no financial advice.",
    )
    parser.add_argument("--file", default=str(DEFAULT_FILE),
                        help="chain file, JSON or CSV")
    parser.add_argument("--spot", type=float, default=None,
                        help="override the spot in the file")
    sub = parser.add_subparsers(dest="command", required=True)

    summary = sub.add_parser("summary", help="headline numbers and hedge flow")
    summary.add_argument("--format", choices=["text", "json"], default="text")

    strikes = sub.add_parser("strikes", help="gamma exposure by strike")
    strikes.add_argument("--format",
                         choices=["text", "markdown", "csv", "json"],
                         default="text")

    profile = sub.add_parser("profile", help="net GEX across spot levels")
    profile.add_argument("--format", choices=["text", "csv", "json"],
                         default="text")

    chart = sub.add_parser("chart", help="chart of net GEX by strike")
    chart.add_argument("--format", choices=["ascii", "svg"], default="ascii")
    chart.add_argument("--out", default=None, help="write to this file")

    dashboard = sub.add_parser("dashboard", help="standalone HTML dashboard")
    dashboard.add_argument("--out", default="dashboard.html",
                           help="file to write (default dashboard.html)")

    sub.add_parser("validate", help="check the chain file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        chain = load_chain(args.file)
        if args.spot is not None:
            if args.spot <= 0:
                raise ValueError("spot must be positive")
            chain.spot = args.spot
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.command == "summary":
        if args.format == "json":
            print(report.to_json(exposure.summary(chain)), end="")
        else:
            print(report.summary_text(chain), end="")
    elif args.command == "strikes":
        if args.format == "text":
            print(report.strikes_text(chain), end="")
        elif args.format == "markdown":
            print(report.strikes_markdown(chain), end="")
        elif args.format == "csv":
            print(report.to_csv(report.strikes_rows(chain)), end="")
        else:
            print(report.to_json(report.strikes_rows(chain)), end="")
    elif args.command == "profile":
        if args.format == "text":
            print(report.profile_text(chain), end="")
        elif args.format == "csv":
            print(report.to_csv(report.profile_rows(chain)), end="")
        else:
            print(report.to_json(report.profile_rows(chain)), end="")
    elif args.command == "chart":
        text = (report.ascii_chart(chain) if args.format == "ascii"
                else report.svg_chart(chain))
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"wrote {args.out}")
        else:
            print(text, end="")
    elif args.command == "dashboard":
        Path(args.out).write_text(report.html_dashboard(chain),
                                  encoding="utf-8")
        print(f"wrote {args.out}")
    elif args.command == "validate":
        warnings = chain_warnings(chain)
        print(f"{chain.underlying}: {len(chain.contracts)} contract lines, "
              f"spot {chain.spot:,.2f}")
        for warning in warnings:
            print(f"warning: {warning}")
        if warnings:
            return 1
        print("no warnings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
