"""Baseline regression comparison for CI cost budgets.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import Config
from .errors import CicostError
from .fingerprint import make_fingerprint
from .model import Finding, WorkflowEstimate

MAX_BASELINE_BYTES = 8_000_000
_SCHEMA = "baysoz-cicost/1"
_MIN_MEANINGFUL_DELTA_USD = 1.0


class BaselineError(CicostError):
    """A baseline document is unreadable or incompatible."""


def load_baseline(path: Path) -> dict[str, Any]:
    """Load and validate a previous JSON report."""

    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise BaselineError(f"cannot read baseline {path}: {exc}") from exc
    if len(raw) > MAX_BASELINE_BYTES:
        raise BaselineError("baseline exceeds the 8 MB safety limit")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BaselineError(f"baseline {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise BaselineError("baseline root must be an object")
    if data.get("schema") != _SCHEMA:
        raise BaselineError(
            f"baseline schema must be {_SCHEMA!r}, found {data.get('schema')!r}"
        )
    monthly = data.get("monthly")
    if not isinstance(monthly, dict):
        raise BaselineError("baseline is missing a monthly object")
    if not isinstance(monthly.get("cost_usd"), (int, float)):
        raise BaselineError("baseline monthly.cost_usd must be a number")
    if not isinstance(data.get("workflows"), list):
        raise BaselineError("baseline is missing a workflows array")
    return data


def _baseline_finding(
    key: str,
    workflow: str,
    message: str,
    detail: dict[str, Any],
    severity: str,
) -> Finding:
    rule = "BC018" if severity == "error" else "BC021"
    return Finding(
        rule=rule,
        severity=severity,
        message=message,
        workflow=workflow,
        job=None,
        fingerprint=make_fingerprint(rule, workflow, None, key),
        detail=tuple(sorted(detail.items())),
        help_uri=(
            "https://github.com/yazilimbaysoz-svg/baysoz-cicost/blob/main/"
            f"docs/RULES.md#{rule.lower()}"
        ),
    )


def compare_baseline(
    estimates: tuple[WorkflowEstimate, ...],
    monthly_cost_usd: float,
    baseline: dict[str, Any],
    config: Config,
) -> list[Finding]:
    """Return budget and per-workflow regression findings."""

    findings: list[Finding] = []
    base_monthly = float(baseline["monthly"]["cost_usd"])
    threshold = config.budget.max_cost_increase_pct
    delta = round(monthly_cost_usd - base_monthly, 2)
    percent = (
        round((delta / base_monthly) * 100.0, 2) if base_monthly > 0 else 100.0
    )
    if monthly_cost_usd > config.budget.max_monthly_usd:
        findings.append(
            _baseline_finding(
                "absolute-budget",
                "<scan>",
                f"Modelled monthly cost ${monthly_cost_usd:.2f} exceeds the absolute "
                f"budget ${config.budget.max_monthly_usd:.2f}.",
                {
                    "monthly_cost_usd": monthly_cost_usd,
                    "max_monthly_usd": config.budget.max_monthly_usd,
                },
                "error",
            )
        )
    if delta >= _MIN_MEANINGFUL_DELTA_USD and percent > threshold:
        findings.append(
            _baseline_finding(
                "baseline-regression",
                "<scan>",
                f"Modelled monthly cost rose ${delta:.2f} ({percent:.2f}%) over the "
                f"baseline; allowed increase is {threshold:.2f}%.",
                {
                    "baseline_cost_usd": round(base_monthly, 2),
                    "current_cost_usd": round(monthly_cost_usd, 2),
                    "delta_usd": delta,
                    "delta_percent": percent,
                    "threshold_percent": threshold,
                },
                "error",
            )
        )

    baseline_workflows: dict[str, float] = {}
    for entry in baseline.get("workflows", []):
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        value = entry.get("monthly_cost_usd")
        if isinstance(path, str) and isinstance(value, (int, float)):
            baseline_workflows[path] = float(value)
    for estimate in estimates:
        previous = baseline_workflows.get(estimate.path)
        if previous is None:
            continue
        workflow_delta = round(estimate.monthly_cost_usd - previous, 2)
        workflow_percent = (
            round((workflow_delta / previous) * 100.0, 2) if previous > 0 else 100.0
        )
        if (
            workflow_delta >= _MIN_MEANINGFUL_DELTA_USD
            and workflow_percent > threshold
        ):
            findings.append(
                _baseline_finding(
                    f"workflow:{estimate.path}",
                    estimate.path,
                    f"Workflow cost rose ${workflow_delta:.2f} "
                    f"({workflow_percent:.2f}%) over the baseline.",
                    {
                        "baseline_cost_usd": round(previous, 2),
                        "current_cost_usd": round(estimate.monthly_cost_usd, 2),
                        "delta_usd": workflow_delta,
                        "delta_percent": workflow_percent,
                    },
                    "warning",
                )
            )
    return findings
