from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, cast

from .workflows import run_smoke_comm, run_stock_research_kickoff


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agent-bot-comm", description="Local Hermes agent message bus workflows")
    subparsers = parser.add_subparsers(dest="command", required=True)

    smoke = subparsers.add_parser("smoke", help="Run the three-agent write-and-hand-off smoke test")
    smoke.add_argument("--output-dir", type=Path, default=None, help="Directory to write the agent markdown files")
    smoke.add_argument("--db-path", type=Path, default=None, help="SQLite database path for the message bus")
    smoke.add_argument("--timeout", type=float, default=5.0, help="Seconds to wait for the chain to finish")

    kickoff = subparsers.add_parser("kickoff", help="Run the stock-research kickoff workflow")
    kickoff.add_argument("--ticker", type=str, default=None, help="Stock ticker or symbol to research")
    kickoff.add_argument("--output-dir", type=Path, default=None, help="Directory to write the agent markdown files")
    kickoff.add_argument("--db-path", type=Path, default=None, help="SQLite database path for the message bus")
    kickoff.add_argument("--timeout", type=float, default=5.0, help="Seconds to wait for the chain to finish")

    return parser


def _print_result(result: dict[str, Any]) -> None:
    print(f"output_dir: {result['output_dir']}")
    print(f"db_path: {result['db_path']}")
    print("messages:")
    for i, (label, sender, target, message) in enumerate(
        cast(list[tuple[str, str, str, str]], result["messages"]),
        1,
    ):
        print(f"  {i}. {label} <= {sender} -> {target} | {message}")
    print("files:")
    for file_path in cast(list[str], result["files"]):
        print(f"  {file_path}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "smoke":
        result = cast(
            dict[str, Any],
            run_smoke_comm(output_dir=args.output_dir, db_path=args.db_path, timeout=args.timeout),
        )
        _print_result(result)
        return 0

    if args.command == "kickoff":
        result = cast(
            dict[str, Any],
            run_stock_research_kickoff(
                output_dir=args.output_dir,
                db_path=args.db_path,
                timeout=args.timeout,
                ticker=args.ticker,
            ),
        )
        _print_result(result)
        return 0

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
