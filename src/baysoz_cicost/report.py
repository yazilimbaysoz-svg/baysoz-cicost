"""Deterministic text, JSON, SARIF 2.1.0 and Markdown rendering.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
from typing import Any

from .model import Finding, ScanResult
from .rules import RULES
from .version import ATTRIBUTION, HOMEPAGE, VENDOR, __version__

_FORMATS = ("text", "json", "sarif", "markdown")
_SARIF_LEVEL = {"error": "error", "warning": "warning", "info": "note"}


def formats() -> tuple[str, ...]:
    return _FORMATS


def _safe(text: str) -> str:
    return "".join(
        character
        for character in text
        if character in "\n\t" or character.isprintable()
    )


def _finding_line(finding: Finding) -> str:
    location = finding.workflow
    if finding.job:
        location += f":{finding.job}"
    return (
        f"  [{finding.severity.upper():<7}] {finding.rule} {_safe(location)} — "
        f"{_safe(finding.message)}\n"
        f"            fingerprint {finding.fingerprint}"
    )


def to_text(result: ScanResult) -> str:
    lines: list[str] = [
        f"baysoz-cicost {__version__} — {ATTRIBUTION}",
        f"Scanned {result.files_scanned} workflow file(s)",
        "",
        "MONTHLY ESTIMATE",
        f"  Total: ${result.monthly_cost_usd:,.2f} "
        f"({result.monthly_billed_minutes:,.2f} billed minutes)",
    ]
    for event, cost in result.per_event_monthly_cost_usd.items():
        runs = result.monthly_events.get(event, 0.0)
        lines.append(
            f"  {_safe(event):<20} ${cost:>10,.2f}   "
            f"({runs:g} workflow runs/month)"
        )
    lines.extend(["", "WORKFLOW BREAKDOWN"])
    if not result.estimates:
        lines.append("  (none)")
    for estimate in result.estimates:
        lines.append(
            f"  {_safe(estimate.path)}  one run ${estimate.run_cost_usd:,.2f} | "
            f"{estimate.run_billed_minutes:g} billed min | "
            f"{estimate.critical_path_seconds / 60.0:,.2f} min critical path | "
            f"x{estimate.parallelism:g} parallelism | "
            f"${estimate.monthly_cost_usd:,.2f}/month"
        )
        for job_id, cost in estimate.job_costs.items():
            lines.append(
                f"    - {_safe(job_id)}: ${cost['cost_usd']:,.2f}/run, "
                f"{cost['instances']} instance(s), "
                f"{', '.join(cost['runner_classes']) or 'n/a'}"
            )
    counts = result.severity_counts()
    lines.extend(
        [
            "",
            f"FINDINGS ({counts['error']} error, {counts['warning']} warning, "
            f"{counts['info']} info)",
        ]
    )
    if not result.findings:
        lines.append("  No findings.")
    for finding in result.findings:
        lines.append(_finding_line(finding))
    lines.extend(["", "ASSUMPTIONS"])
    for assumption in result.assumptions:
        lines.append(f"  - {assumption}")
    if result.errors:
        lines.extend(["", "PARSE ERRORS"])
        for error in result.errors:
            lines.append(f"  - {_safe(error)}")
    lines.append("")
    return "\n".join(lines)


def to_json(result: ScanResult) -> str:
    return json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"


def to_sarif(result: ScanResult) -> str:
    rules = [
        {
            "id": meta.id,
            "name": meta.title,
            "shortDescription": {"text": meta.title},
            "fullDescription": {"text": meta.description},
            "helpUri": (
                "https://github.com/yazilimbaysoz-svg/baysoz-cicost/blob/main/"
                f"docs/RULES.md#{meta.id.lower()}"
            ),
            "defaultConfiguration": {"level": _SARIF_LEVEL[meta.severity]},
            "properties": {"tags": ["ci", "cost", "finops", "devops"]},
        }
        for meta in RULES.values()
    ]
    results: list[dict[str, Any]] = []
    for finding in result.findings:
        results.append(
            {
                "ruleId": finding.rule,
                "level": _SARIF_LEVEL[finding.severity],
                "message": {"text": _safe(finding.message)},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": finding.workflow},
                            "region": {"startLine": 1, "startColumn": 1},
                        }
                    }
                ],
                "partialFingerprints": {
                    "baysozCicost/v1": finding.fingerprint
                },
                "properties": {
                    "job": finding.job,
                    "detail": dict(finding.detail),
                },
            }
        )
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "baysoz-cicost",
                        "fullName": f"baysoz-cicost — {VENDOR}",
                        "organization": VENDOR,
                        "informationUri": HOMEPAGE,
                        "version": __version__,
                        "semanticVersion": __version__,
                        "rules": rules,
                    }
                },
                "invocations": [
                    {
                        "executionSuccessful": not result.errors,
                        "toolExecutionNotifications": [],
                    }
                ],
                "results": results,
                "properties": {
                    "attribution": ATTRIBUTION,
                    "monthlyCostUsd": result.monthly_cost_usd,
                    "monthlyBilledMinutes": result.monthly_billed_minutes,
                    "months": 1,
                    "assumptions": list(result.assumptions),
                },
            }
        ],
    }
    return json.dumps(sarif, indent=2, sort_keys=True) + "\n"


def _md_cell(text: str) -> str:
    return _safe(text).replace("|", "\\|").replace("\n", " ")


def to_markdown(result: ScanResult) -> str:
    lines: list[str] = [
        "# baysoz-cicost report",
        "",
        f"> **{VENDOR}** <baysozlabs@proton.me> — deterministic CI cost and waste "
        f"audit ({__version__}).",
        "",
        f"- Workflow files scanned: **{result.files_scanned}**",
        f"- Modelled monthly cost: **${result.monthly_cost_usd:,.2f}**",
        f"- Modelled monthly billed minutes: **{result.monthly_billed_minutes:,.2f}**",
        "",
        "## Workflows",
        "",
        "| Workflow | One run | Billed min/run | Critical path | Parallelism | "
        "Monthly |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for estimate in result.estimates:
        lines.append(
            f"| {_md_cell(estimate.path)} | ${estimate.run_cost_usd:,.2f} | "
            f"{estimate.run_billed_minutes:g} | "
            f"{estimate.critical_path_seconds / 60.0:,.2f} min | "
            f"x{estimate.parallelism:g} | ${estimate.monthly_cost_usd:,.2f} |"
        )
    counts = result.severity_counts()
    lines.extend(
        [
            "",
            "## Findings",
            "",
            f"{counts['error']} error, {counts['warning']} warning, "
            f"{counts['info']} info.",
            "",
        ]
    )
    if not result.findings:
        lines.append("No findings.")
    else:
        lines.extend(
            [
                "| Severity | Rule | Location | Message | Fingerprint |",
                "|---|---|---|---|---|",
            ]
        )
        for finding in result.findings:
            location = finding.workflow
            if finding.job:
                location += f":{finding.job}"
            lines.append(
                f"| {finding.severity} | {finding.rule} | "
                f"{_md_cell(location)} | {_md_cell(finding.message)} | "
                f"`{finding.fingerprint}` |"
            )
    lines.extend(["", "## Assumptions", ""])
    for assumption in result.assumptions:
        lines.append(f"- {_safe(assumption)}")
    lines.append("")
    return "\n".join(lines)


def render(result: ScanResult, fmt: str) -> str:
    if fmt == "text":
        return to_text(result)
    if fmt == "json":
        return to_json(result)
    if fmt == "sarif":
        return to_sarif(result)
    if fmt == "markdown":
        return to_markdown(result)
    raise ValueError(f"unknown format {fmt!r}")
