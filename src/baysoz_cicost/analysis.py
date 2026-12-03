"""Scan orchestration, estimation, waiver handling and aggregation.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import datetime as _dt
import fnmatch
from pathlib import Path
from typing import Any

from .baseline import compare_baseline
from .config import Config
from .cron import monthly_occurrences
from .errors import CronError, ParseError
from .fingerprint import make_fingerprint
from .graph import analyze_graph
from .model import (
    SEVERITY_RANK,
    Finding,
    ScanResult,
    Workflow,
    WorkflowEstimate,
)
from .parser import discover_workflow_files, load_workflow_file
from .rules import RULES, evaluate_workflow

_HELP_BASE = (
    "https://github.com/yazilimbaysoz-svg/baysoz-cicost/blob/main/docs/RULES.md"
)


def _estimate(workflow: Workflow, config: Config) -> WorkflowEstimate:
    graph = analyze_graph(workflow.jobs)
    job_costs: dict[str, dict[str, Any]] = {}
    run_raw = 0.0
    run_billed = 0.0
    run_cost = 0.0
    for job_id, job in workflow.jobs.items():
        job_costs[job_id] = {
            "name": job.name,
            "instances": len(job.instances),
            "matrix_size": job.matrix_size,
            "runner_classes": list(job.runner_classes),
            "raw_minutes": job.raw_minutes,
            "billed_minutes": job.billed_minutes,
            "cost_usd": job.cost_usd,
            "wall_seconds": job.wall_seconds,
        }
        run_raw += job.raw_minutes
        run_billed += job.billed_minutes
        run_cost += job.cost_usd

    schedule_cron_runs = 0.0
    trigger = workflow.trigger_for("schedule")
    if trigger is not None:
        for expression in trigger.cron:
            try:
                schedule_cron_runs += monthly_occurrences(expression)
            except CronError:
                continue

    events = workflow.events()
    per_event_cost: dict[str, float] = {}
    monthly_runs: dict[str, float] = {}
    monthly_cost = 0.0
    monthly_billed = 0.0
    for event in events:
        runs = config.monthly_runs_for(event, schedule_cron_runs)
        per_event_cost[event] = round(run_cost, 6)
        monthly_runs[event] = runs
        monthly_cost += run_cost * runs
        monthly_billed += run_billed * runs

    return WorkflowEstimate(
        path=workflow.path,
        name=workflow.name,
        events=events,
        job_costs=job_costs,
        run_raw_minutes=round(run_raw, 6),
        run_billed_minutes=round(run_billed, 6),
        run_cost_usd=round(run_cost, 6),
        critical_path_seconds=graph.critical_path_seconds,
        parallelism=graph.parallelism,
        per_event_cost_usd=per_event_cost,
        monthly_runs=monthly_runs,
        monthly_cost_usd=round(monthly_cost, 6),
        monthly_billed_minutes=round(monthly_billed, 6),
    )


def _assumptions(config: Config) -> tuple[str, ...]:
    events = ", ".join(
        f"{event}={runs:g}"
        for event, runs in sorted(config.monthly_events.items())
    )
    return (
        "Runner prices and multipliers are modelled defaults; verify them against "
        "current GitHub billing before making financial decisions.",
        "Monthly event volumes are assumptions, not measurements: " + events + ".",
        "Scheduled workflow frequency is averaged over the fixed 2024-2027 "
        "calendar window and divided by 48 months.",
        "Step durations are transparent substring heuristics; override them with "
        "[[durations]] entries in the configuration file.",
        "Each matrix leg is billed as a separate job, rounded up to a whole minute.",
        "Self-hosted runners are excluded from GitHub-hosted minute estimates.",
    )


def _waiver_matches(waiver: Any, finding: Finding) -> bool:
    if waiver.fingerprint:
        return waiver.fingerprint == finding.fingerprint
    if waiver.rule not in ("*", finding.rule):
        return False
    if not fnmatch.fnmatchcase(finding.workflow, waiver.workflow):
        return False
    if waiver.job != "*" and finding.job != waiver.job:
        return False
    return True


def _apply_waivers(
    findings: list[Finding],
    config: Config,
    today: _dt.date,
) -> tuple[list[Finding], int]:
    known_rules = set(RULES)
    extra: list[Finding] = []
    for waiver in config.waivers:
        if waiver.rule not in known_rules and waiver.rule != "*":
            extra.append(
                Finding(
                    rule="BC020",
                    severity=RULES["BC020"].severity,
                    message=f"Waiver references unknown rule {waiver.rule!r}.",
                    workflow=waiver.workflow if waiver.workflow != "*" else "<config>",
                    job=waiver.job if waiver.job != "*" else None,
                    fingerprint=make_fingerprint(
                        "BC020",
                        waiver.workflow,
                        waiver.job,
                        waiver.rule,
                    ),
                    detail=(("rule", waiver.rule),),
                    help_uri=f"{_HELP_BASE}#bc020",
                )
            )
    kept: list[Finding] = []
    expired: list[Finding] = []
    suppressed = 0
    for finding in findings:
        match = next(
            (waiver for waiver in config.waivers if _waiver_matches(waiver, finding)),
            None,
        )
        if match is None:
            kept.append(finding)
            continue
        if match.expired_on(today):
            kept.append(finding)
            expired.append(
                Finding(
                    rule="BC019",
                    severity=RULES["BC019"].severity,
                    message=(
                        f"Waiver for {finding.rule} expired on {match.expires}; the "
                        "underlying finding is active again."
                    ),
                    workflow=finding.workflow,
                    job=finding.job,
                    fingerprint=make_fingerprint(
                        "BC019",
                        finding.workflow,
                        finding.job,
                        match.expires + ":" + finding.fingerprint,
                    ),
                    detail=(
                        ("rule", finding.rule),
                        ("waiver_expires", match.expires),
                        ("reason", match.reason),
                    ),
                    help_uri=f"{_HELP_BASE}#bc019",
                )
            )
        else:
            suppressed += 1
    return kept + extra + expired, suppressed


def _dedupe(findings: list[Finding]) -> tuple[Finding, ...]:
    ordered = sorted(
        findings,
        key=lambda item: (
            item.workflow,
            item.job or "",
            item.rule,
            item.fingerprint,
            item.message,
        ),
    )
    seen: set[tuple[str, str, str]] = set()
    unique: list[Finding] = []
    for finding in ordered:
        marker = (finding.rule, finding.fingerprint, finding.message)
        if marker in seen:
            continue
        seen.add(marker)
        unique.append(finding)
    return tuple(unique)


def _parse_error_finding(display_path: str, message: str) -> Finding:
    return Finding(
        rule="BC030",
        severity=RULES["BC030"].severity,
        message=message,
        workflow=display_path,
        job=None,
        fingerprint=make_fingerprint("BC030", display_path, None, "parse"),
        detail=(("error", message),),
        help_uri=f"{_HELP_BASE}#bc030",
    )


def run_scan(
    path: Path,
    config: Config,
    *,
    today: _dt.date | None = None,
    baseline: dict[str, Any] | None = None,
) -> ScanResult:
    """Scan workflow files and return a complete, deterministic result."""

    today = today or _dt.date.today()
    files, base = discover_workflow_files(path)
    workflows: list[Workflow] = []
    findings: list[Finding] = []
    errors: list[str] = []
    for file_path in files:
        try:
            display = file_path.relative_to(base).as_posix()
        except ValueError:
            display = file_path.name
        try:
            workflow = load_workflow_file(file_path, display, config)
        except ParseError as exc:
            errors.append(str(exc))
            findings.append(_parse_error_finding(display, str(exc)))
            continue
        workflows.append(workflow)
        findings.extend(evaluate_workflow(workflow, config))

    if not files:
        findings.append(
            Finding(
                rule="BC034",
                severity=RULES["BC034"].severity,
                message="No .yml or .yaml workflow files were found in the scan path.",
                workflow="<scan>",
                job=None,
                fingerprint=make_fingerprint("BC034", "<scan>", None, "empty"),
                detail=(("path", str(path)),),
                help_uri=f"{_HELP_BASE}#bc034",
            )
        )

    estimates = tuple(_estimate(workflow, config) for workflow in workflows)
    monthly_cost = round(sum(item.monthly_cost_usd for item in estimates), 6)
    monthly_billed = round(
        sum(item.monthly_billed_minutes for item in estimates), 6
    )
    per_event: dict[str, float] = {}
    workflow_runs: dict[str, float] = {}
    for estimate in estimates:
        for event, runs in estimate.monthly_runs.items():
            workflow_runs[event] = round(workflow_runs.get(event, 0.0) + runs, 4)
            per_event[event] = round(
                per_event.get(event, 0.0)
                + estimate.per_event_cost_usd.get(event, 0.0) * runs,
                6,
            )

    if baseline is not None:
        findings.extend(
            compare_baseline(estimates, monthly_cost, baseline, config)
        )

    findings, _suppressed = _apply_waivers(findings, config, today)
    final = _dedupe(findings)
    return ScanResult(
        workflows=tuple(workflows),
        estimates=estimates,
        findings=final,
        monthly_cost_usd=monthly_cost,
        monthly_billed_minutes=monthly_billed,
        per_event_monthly_cost_usd=dict(sorted(per_event.items())),
        monthly_events=dict(sorted(workflow_runs.items())),
        assumptions=_assumptions(config),
        files_scanned=len(files),
        errors=tuple(errors),
    )


def worst_rank(result: ScanResult) -> int:
    worst = 0
    for finding in result.findings:
        worst = max(worst, SEVERITY_RANK[finding.severity])
    return worst
