"""Command-line interface for baysoz-cicost.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as _dt
import sys
from pathlib import Path

from .analysis import run_scan, worst_rank
from .baseline import load_baseline
from .config import Config, load_config
from .errors import CicostError
from .report import formats, render
from .rules import RULES
from .version import ATTRIBUTION, __version__

_FAIL_RANK = {"none": 0, "info": 1, "warning": 2, "error": 3}
_EXIT_OK = 0
_EXIT_FAILED = 1
_EXIT_USAGE = 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="baysoz-cicost",
        description=(
            "Deterministic offline GitHub Actions CI cost, waste and reliability "
            f"auditor by {ATTRIBUTION}."
        ),
        epilog=(
            f"{ATTRIBUTION} — MIT licensed. Model, do not measure: every estimate "
            "is a configurable heuristic. Report issues at "
            "https://github.com/yazilimbaysoz-svg/baysoz-cicost/issues"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=None,
        help=(
            "workflow file or directory (default: auto-detect .github/workflows, "
            "otherwise the current directory)"
        ),
    )
    parser.add_argument(
        "--format",
        "-f",
        choices=formats(),
        default="text",
        help="report format (default: text)",
    )
    parser.add_argument(
        "--output",
        "-o",
        metavar="FILE",
        default=None,
        help="write the report to FILE instead of stdout",
    )
    parser.add_argument(
        "--config",
        "-c",
        metavar="FILE",
        default=None,
        help="TOML configuration file with budgets, prices, durations and waivers",
    )
    parser.add_argument(
        "--baseline",
        "-b",
        metavar="FILE",
        default=None,
        help="previous JSON report used for cost-regression gating",
    )
    parser.add_argument(
        "--fail-on",
        choices=("error", "warning", "info", "none"),
        default="warning",
        help="lowest severity that makes the process exit 1 (default: warning)",
    )
    parser.add_argument(
        "--max-monthly-usd",
        type=float,
        default=None,
        metavar="USD",
        help="override the monthly cost budget",
    )
    parser.add_argument(
        "--today",
        metavar="YYYY-MM-DD",
        default=None,
        help="reference date for waiver expiry (default: system date)",
    )
    parser.add_argument(
        "--list-rules",
        action="store_true",
        help="print the rule catalogue and exit",
    )
    parser.add_argument(
        "--explain",
        metavar="RULE",
        default=None,
        help="explain one rule identifier and exit",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="suppress the report on stdout; the exit status still gates",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"baysoz-cicost {__version__} — {ATTRIBUTION}",
    )
    return parser


def _rules_table() -> str:
    lines = [
        f"baysoz-cicost {__version__} — {ATTRIBUTION}",
        "",
        f"{'RULE':<7} {'SEVERITY':<8} TITLE",
    ]
    for meta in RULES.values():
        lines.append(f"{meta.id:<7} {meta.severity:<8} {meta.title}")
    return "\n".join(lines) + "\n"


def _explain(rule_id: str) -> int:
    meta = RULES.get(rule_id.upper())
    if meta is None:
        sys.stderr.write(
            f"baysoz-cicost: unknown rule {rule_id!r}. "
            "Use --list-rules to see the catalogue.\n"
        )
        return _EXIT_USAGE
    url = (
        "https://github.com/yazilimbaysoz-svg/baysoz-cicost/blob/main/"
        f"docs/RULES.md#{meta.id.lower()}"
    )
    sys.stdout.write(
        f"{meta.id} [{meta.severity}] {meta.title}\n\n"
        f"{meta.description}\n\n"
        f"Reference: {url}\n"
        f"Maintained by {ATTRIBUTION}\n"
    )
    return _EXIT_OK


def _parse_today(raw: str | None) -> _dt.date:
    if raw is None:
        return _dt.date.today()
    try:
        return _dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise CicostError(f"--today must be YYYY-MM-DD, got {raw!r}") from exc


def _apply_budget_override(config: Config, value: float | None) -> Config:
    if value is None:
        return config
    if value < 0:
        raise CicostError("--max-monthly-usd must be non-negative")
    budget = dataclasses.replace(config.budget, max_monthly_usd=float(value))
    return dataclasses.replace(config, budget=budget)


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.list_rules:
        sys.stdout.write(_rules_table())
        return _EXIT_OK
    if args.explain:
        return _explain(args.explain)

    try:
        today = _parse_today(args.today)
        config = load_config(Path(args.config) if args.config else None)
        config = _apply_budget_override(config, args.max_monthly_usd)
        baseline = (
            load_baseline(Path(args.baseline)) if args.baseline else None
        )
        target = Path(args.path) if args.path else Path(".")
        result = run_scan(target, config, today=today, baseline=baseline)
        report = render(result, args.format)
    except CicostError as exc:
        sys.stderr.write(f"baysoz-cicost: {exc}\n")
        return _EXIT_USAGE

    if args.output:
        try:
            Path(args.output).write_text(report, encoding="utf-8")
        except OSError as exc:
            sys.stderr.write(f"baysoz-cicost: cannot write {args.output}: {exc}\n")
            return _EXIT_USAGE
    elif not args.quiet:
        sys.stdout.write(report)

    threshold = _FAIL_RANK[args.fail_on]
    if threshold and worst_rank(result) >= threshold:
        return _EXIT_FAILED
    return _EXIT_OK
