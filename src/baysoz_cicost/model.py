"""Core data model for the baysoz-cicost analyzer.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SEVERITIES: tuple[str, ...] = ("error", "warning", "info")
SEVERITY_RANK: dict[str, int] = {"error": 3, "warning": 2, "info": 1}


@dataclass(frozen=True, slots=True)
class Trigger:
    """A single GitHub Actions trigger event with its filters."""

    event: str
    branches: tuple[str, ...] = ()
    branches_ignore: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    paths_ignore: tuple[str, ...] = ()
    types: tuple[str, ...] = ()
    cron: tuple[str, ...] = ()

    def has_branch_filter(self) -> bool:
        return bool(self.branches or self.branches_ignore)

    def has_path_filter(self) -> bool:
        return bool(self.paths or self.paths_ignore)


@dataclass(frozen=True, slots=True)
class MatrixInstance:
    """One expanded combination of a strategy.matrix block."""

    axes: tuple[tuple[str, str], ...]
    runner_label: str
    runner_class: str
    wall_seconds: float
    raw_minutes: float
    billed_minutes: float
    cost_usd: float

    @property
    def axes_dict(self) -> dict[str, str]:
        return dict(self.axes)


@dataclass(frozen=True, slots=True)
class Step:
    """A normalized workflow step."""

    index: int
    name: str
    uses: str | None
    run: str | None
    with_: tuple[tuple[str, str], ...]
    if_: str | None
    continue_on_error: bool
    timeout_minutes: float | None
    duration_seconds: float


@dataclass(slots=True)
class Job:
    """A normalized workflow job, including expanded matrix instances."""

    id: str
    name: str
    runs_on_raw: Any
    needs: tuple[str, ...]
    if_: str | None
    timeout_minutes: float | None
    fail_fast: bool
    max_parallel: int | None
    matrix_size: int
    matrix_opaque: bool
    matrix_note: str | None
    steps: tuple[Step, ...]
    instances: tuple[MatrixInstance, ...] = ()
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def raw_minutes(self) -> float:
        return round(sum(i.raw_minutes for i in self.instances), 6)

    @property
    def billed_minutes(self) -> float:
        return round(sum(i.billed_minutes for i in self.instances), 6)

    @property
    def cost_usd(self) -> float:
        return round(sum(i.cost_usd for i in self.instances), 6)

    @property
    def wall_seconds(self) -> float:
        """Longest single matrix leg, i.e. the job-group wall clock."""
        if not self.instances:
            return 0.0
        return round(max(i.wall_seconds for i in self.instances), 6)

    @property
    def runner_classes(self) -> tuple[str, ...]:
        return tuple(sorted({i.runner_class for i in self.instances}))


@dataclass(slots=True)
class Workflow:
    """A normalized GitHub Actions workflow file."""

    path: str
    name: str
    triggers: tuple[Trigger, ...]
    concurrency: dict[str, Any] | None
    permissions: Any
    env: dict[str, Any]
    jobs: dict[str, Job]
    raw: dict[str, Any] = field(default_factory=dict)

    def events(self) -> tuple[str, ...]:
        return tuple(sorted({t.event for t in self.triggers}))

    def trigger_for(self, event: str) -> Trigger | None:
        for trigger in self.triggers:
            if trigger.event == event:
                return trigger
        return None


@dataclass(frozen=True, slots=True)
class Finding:
    """A deterministic, fingerprinted audit finding."""

    rule: str
    severity: str
    message: str
    workflow: str
    job: str | None = None
    fingerprint: str = ""
    detail: tuple[tuple[str, Any], ...] = ()
    help_uri: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "message": self.message,
            "workflow": self.workflow,
            "job": self.job,
            "fingerprint": self.fingerprint,
            "detail": dict(self.detail),
            "help_uri": self.help_uri,
        }


@dataclass(slots=True)
class WorkflowEstimate:
    """Cost and wall-clock estimate for one workflow."""

    path: str
    name: str
    events: tuple[str, ...]
    job_costs: dict[str, dict[str, float]]
    run_raw_minutes: float
    run_billed_minutes: float
    run_cost_usd: float
    critical_path_seconds: float
    parallelism: float
    per_event_cost_usd: dict[str, float]
    monthly_runs: dict[str, float]
    monthly_cost_usd: float
    monthly_billed_minutes: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "name": self.name,
            "events": list(self.events),
            "jobs": self.job_costs,
            "one_run": {
                "raw_minutes": self.run_raw_minutes,
                "billed_minutes": self.run_billed_minutes,
                "cost_usd": self.run_cost_usd,
                "critical_path_seconds": self.critical_path_seconds,
                "parallelism": self.parallelism,
            },
            "per_event_cost_usd": self.per_event_cost_usd,
            "monthly_runs": self.monthly_runs,
            "monthly_cost_usd": self.monthly_cost_usd,
            "monthly_billed_minutes": self.monthly_billed_minutes,
        }


@dataclass(slots=True)
class ScanResult:
    """Aggregate result of a scan across many workflow files."""

    workflows: tuple[Workflow, ...]
    estimates: tuple[WorkflowEstimate, ...]
    findings: tuple[Finding, ...]
    monthly_cost_usd: float
    monthly_billed_minutes: float
    per_event_monthly_cost_usd: dict[str, float]
    monthly_events: dict[str, float]
    assumptions: tuple[str, ...]
    files_scanned: int
    errors: tuple[str, ...] = ()

    def severity_counts(self) -> dict[str, int]:
        counts = {severity: 0 for severity in SEVERITIES}
        for finding in self.findings:
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
        return counts

    def worst_severity(self) -> str | None:
        worst: str | None = None
        for finding in self.findings:
            if worst is None or SEVERITY_RANK[finding.severity] > SEVERITY_RANK[worst]:
                worst = finding.severity
        return worst

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "baysoz-cicost/1",
            "tool": {
                "name": "baysoz-cicost",
                "vendor": "Baysöz Labs",
                "contact": "baysozlabs@proton.me",
            },
            "files_scanned": self.files_scanned,
            "monthly": {
                "cost_usd": self.monthly_cost_usd,
                "billed_minutes": self.monthly_billed_minutes,
                "per_event_cost_usd": self.per_event_monthly_cost_usd,
                "workflow_runs_by_event": self.monthly_events,
            },
            "workflows": [estimate.to_dict() for estimate in self.estimates],
            "findings": [finding.to_dict() for finding in self.findings],
            "severity_counts": self.severity_counts(),
            "assumptions": list(self.assumptions),
            "errors": list(self.errors),
        }
