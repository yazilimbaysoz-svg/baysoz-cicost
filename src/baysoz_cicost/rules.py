"""Deterministic cost, waste and reliability rules.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import Config
from .cron import monthly_occurrences
from .errors import CronError
from .fingerprint import make_fingerprint
from .graph import analyze_graph
from .heuristics import (
    INSTALL_SIGNALS,
    has_cache_signal,
    script_has_retry,
)
from .model import Finding, Job, Step, Workflow

HELP_BASE = (
    "https://github.com/yazilimbaysoz-svg/baysoz-cicost/blob/main/docs/RULES.md"
)


@dataclass(frozen=True, slots=True)
class RuleMeta:
    id: str
    title: str
    severity: str
    description: str


RULES: dict[str, RuleMeta] = {
    "BC001": RuleMeta(
        "BC001",
        "Duplicate push and pull_request execution",
        "warning",
        "A workflow triggered by both unfiltered push and pull_request runs twice "
        "for every pull-request commit.",
    ),
    "BC002": RuleMeta(
        "BC002",
        "Missing concurrency cancellation",
        "warning",
        "Superseded pull-request or push runs are allowed to finish, wasting "
        "runner minutes on obsolete commits.",
    ),
    "BC003": RuleMeta(
        "BC003",
        "Matrix fail-fast disabled",
        "warning",
        "A multi-leg matrix keeps running every leg after a failure when fail-fast "
        "is disabled.",
    ),
    "BC004": RuleMeta(
        "BC004",
        "Opaque dynamic matrix",
        "warning",
        "The matrix is computed at runtime, so cost and blast radius cannot be "
        "statically bounded.",
    ),
    "BC005": RuleMeta(
        "BC005",
        "Matrix explosion",
        "error",
        "The expanded matrix exceeds the configured combination budget.",
    ),
    "BC006": RuleMeta(
        "BC006",
        "Missing path filters",
        "info",
        "Push or pull_request triggers run for documentation-only changes because "
        "no paths or paths-ignore filter is declared.",
    ),
    "BC007": RuleMeta(
        "BC007",
        "Missing dependency cache",
        "warning",
        "A job installs or compiles dependencies without a cache action or a "
        "setup action cache input.",
    ),
    "BC008": RuleMeta(
        "BC008",
        "Full-history checkout",
        "info",
        "checkout runs with fetch-depth 0, downloading the entire repository "
        "history when a shallow clone may suffice.",
    ),
    "BC009": RuleMeta(
        "BC009",
        "Missing job timeout",
        "warning",
        "A job has no timeout-minutes value, so a hung step can consume the "
        "platform maximum.",
    ),
    "BC010": RuleMeta(
        "BC010",
        "Expensive runner class",
        "info",
        "macOS runners are billed at a large multiplier relative to Linux.",
    ),
    "BC011": RuleMeta(
        "BC011",
        "Heavy scheduled workload",
        "warning",
        "A scheduled workflow exceeds the configured monthly schedule budget.",
    ),
    "BC012": RuleMeta(
        "BC012",
        "Retry loop multiplier",
        "warning",
        "Retry wrappers multiply the expected cost of a step.",
    ),
    "BC013": RuleMeta(
        "BC013",
        "Continue-on-error on expensive step",
        "info",
        "An expensive step is allowed to fail without failing the job, which can "
        "hide waste and force reruns.",
    ),
    "BC014": RuleMeta(
        "BC014",
        "Artifact retention default",
        "info",
        "An uploaded artifact uses the default retention period, increasing "
        "storage cost.",
    ),
    "BC015": RuleMeta(
        "BC015",
        "Self-hosted runner cost excluded",
        "info",
        "Self-hosted runners are not billed by GitHub; infrastructure cost is not "
        "modelled by this estimate.",
    ),
    "BC016": RuleMeta(
        "BC016",
        "Unknown runner label",
        "warning",
        "A runner label cannot be priced, so the estimate uses the unknown-runner "
        "fallback.",
    ),
    "BC017": RuleMeta(
        "BC017",
        "pull_request_target duplication",
        "warning",
        "pull_request_target and pull_request both run for the same event stream.",
    ),
    "BC018": RuleMeta(
        "BC018",
        "Monthly cost budget regression",
        "error",
        "The modelled monthly cost exceeds the baseline by more than the allowed "
        "percentage or the absolute budget.",
    ),
    "BC019": RuleMeta(
        "BC019",
        "Expired waiver",
        "warning",
        "A cost waiver has expired and no longer suppresses its finding.",
    ),
    "BC020": RuleMeta(
        "BC020",
        "Unknown waiver rule",
        "warning",
        "A waiver references a rule identifier that does not exist.",
    ),
    "BC021": RuleMeta(
        "BC021",
        "Per-workflow cost regression",
        "warning",
        "A workflow became materially more expensive than the baseline.",
    ),
    "BC030": RuleMeta(
        "BC030",
        "Workflow parse error",
        "error",
        "A workflow file could not be safely parsed or normalized.",
    ),
    "BC031": RuleMeta(
        "BC031",
        "Job dependency cycle",
        "error",
        "The needs graph contains a cycle, so the workflow cannot be scheduled "
        "as declared.",
    ),
    "BC032": RuleMeta(
        "BC032",
        "Unknown job dependency",
        "warning",
        "A needs entry references a job that does not exist.",
    ),
    "BC033": RuleMeta(
        "BC033",
        "Invalid cron expression",
        "warning",
        "A schedule cron expression is invalid and its frequency cannot be "
        "estimated.",
    ),
    "BC034": RuleMeta(
        "BC034",
        "No workflow files found",
        "info",
        "The scan path contained no .yml or .yaml workflow files.",
    ),
}


def _finding(
    rule: str,
    workflow: str,
    message: str,
    job: str | None = None,
    key: str = "",
    detail: dict[str, Any] | None = None,
) -> Finding:
    meta = RULES[rule]
    return Finding(
        rule=rule,
        severity=meta.severity,
        message=message,
        workflow=workflow,
        job=job,
        fingerprint=make_fingerprint(rule, workflow, job, key),
        detail=tuple(sorted((detail or {}).items())),
        help_uri=f"{HELP_BASE}#{rule.lower()}",
    )


def _run_cost(workflow: Workflow) -> float:
    return round(sum(job.cost_usd for job in workflow.jobs.values()), 6)


def _with_keys(step: Step) -> tuple[str, ...]:
    return tuple(key for key, _ in step.with_)


def _with_dict(step: Step) -> dict[str, str]:
    return dict(step.with_)


def _is_enabled(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        if "${{" in value:
            return True
        return value.strip().lower() in ("true", "1", "yes")
    if isinstance(value, (int, float)):
        return value != 0
    return False


def _job_has_cache(job: Job) -> bool:
    for step in job.steps:
        if step.uses and has_cache_signal(step.uses, _with_keys(step)):
            return True
    return False


def _install_signals(job: Job) -> list[str]:
    found: set[str] = set()
    for step in job.steps:
        if not step.run:
            continue
        lowered = step.run.lower()
        for signal in INSTALL_SIGNALS:
            if signal in lowered:
                found.add(signal.strip())
    return sorted(found)


def _schedule_runs(workflow: Workflow, config: Config) -> float:
    trigger = workflow.trigger_for("schedule")
    if trigger is None:
        return 0.0
    total = 0.0
    for expression in trigger.cron:
        try:
            total += monthly_occurrences(expression)
        except CronError:
            continue
    return config.monthly_runs_for("schedule", total)


def _trigger_rules(workflow: Workflow, config: Config) -> list[Finding]:
    findings: list[Finding] = []
    events = set(workflow.events())
    run_cost = _run_cost(workflow)

    push = workflow.trigger_for("push")
    pull = workflow.trigger_for("pull_request")
    pr_target = workflow.trigger_for("pull_request_target")
    if push is not None and pull is not None and not push.branches:
        monthly = config.monthly_runs_for("pull_request", 0.0)
        waste = round(run_cost * monthly, 2)
        findings.append(
            _finding(
                "BC001",
                workflow.path,
                "push and pull_request both trigger this workflow without a push "
                f"branch allow-list; modelled duplicate cost is ${waste:.2f}/month.",
                key="push-pull",
                detail={
                    "one_run_cost_usd": run_cost,
                    "pull_request_runs_per_month": monthly,
                    "duplicate_cost_usd": waste,
                },
            )
        )

    if events & {"pull_request", "pull_request_target", "push", "merge_group"}:
        concurrency = workflow.concurrency or {}
        cancel = _is_enabled(concurrency.get("cancel-in-progress")) if concurrency else False
        if not cancel:
            group = concurrency.get("group") if concurrency else None
            state = "no concurrency group" if group is None else "cancellation disabled"
            findings.append(
                _finding(
                    "BC002",
                    workflow.path,
                    f"Superseded runs are not cancelled ({state}); rapid pushes can "
                    "queue obsolete runs.",
                    key="concurrency",
                    detail={"cancel_in_progress": False},
                )
            )

    if pr_target is not None and pull is not None:
        findings.append(
            _finding(
                "BC017",
                workflow.path,
                "pull_request_target and pull_request both trigger this workflow; "
                "the same event stream can consume two runs.",
                key="pr-target",
            )
        )

    relevant = [
        trigger
        for trigger in workflow.triggers
        if trigger.event in ("push", "pull_request")
    ]
    lacking = sorted(
        trigger.event for trigger in relevant if not trigger.has_path_filter()
    )
    if lacking:
        findings.append(
            _finding(
                "BC006",
                workflow.path,
                "No paths or paths-ignore filter on: " + ", ".join(lacking)
                + "; documentation-only changes run the full workflow.",
                key="path-filter",
                detail={"events": lacking},
            )
        )

    schedule_cost = round(run_cost * _schedule_runs(workflow, config), 2)
    if schedule_cost > config.budget.schedule_warn_monthly_usd:
        findings.append(
            _finding(
                "BC011",
                workflow.path,
                f"Scheduled workload is modelled at ${schedule_cost:.2f}/month, above "
                f"the ${config.budget.schedule_warn_monthly_usd:.2f} warning budget.",
                key="schedule",
                detail={"monthly_cost_usd": schedule_cost},
            )
        )

    trigger = workflow.trigger_for("schedule")
    if trigger is not None:
        for index, expression in enumerate(trigger.cron):
            try:
                monthly_occurrences(expression)
            except CronError as exc:
                findings.append(
                    _finding(
                        "BC033",
                        workflow.path,
                        f"Invalid cron expression {expression!r}: {exc}",
                        key=f"cron:{index}",
                        detail={"cron": expression},
                    )
                )
    return findings


def _job_rules(workflow: Workflow, job: Job, config: Config) -> list[Finding]:
    findings: list[Finding] = []

    if job.matrix_size > config.budget.max_matrix_combinations:
        findings.append(
            _finding(
                "BC005",
                workflow.path,
                f"Matrix expands to {job.matrix_size} combinations, above the "
                f"allowed {config.budget.max_matrix_combinations}.",
                job=job.id,
                key="matrix-size",
                detail={
                    "combinations": job.matrix_size,
                    "limit": config.budget.max_matrix_combinations,
                },
            )
        )
    elif job.matrix_opaque:
        findings.append(
            _finding(
                "BC004",
                workflow.path,
                "Matrix is dynamic or non-scalar"
                + (f": {job.matrix_note}" if job.matrix_note else "")
                + "; cost cannot be statically bounded.",
                job=job.id,
                key="matrix-opaque",
                detail={"note": job.matrix_note or ""},
            )
        )

    if job.matrix_size > 1 and not job.fail_fast:
        findings.append(
            _finding(
                "BC003",
                workflow.path,
                f"Matrix has {job.matrix_size} legs with fail-fast disabled; failing "
                "legs do not stop the remaining work.",
                job=job.id,
                key="fail-fast",
                detail={"combinations": job.matrix_size},
            )
        )

    if job.timeout_minutes is None:
        findings.append(
            _finding(
                "BC009",
                workflow.path,
                "Job has no timeout-minutes; a hung step can run to the platform "
                "maximum.",
                job=job.id,
                key="timeout",
            )
        )

    signals = _install_signals(job)
    if signals and not _job_has_cache(job):
        findings.append(
            _finding(
                "BC007",
                workflow.path,
                "Dependency installation/build detected without a cache: "
                + ", ".join(signals)
                + ".",
                job=job.id,
                key="cache",
                detail={"signals": signals},
            )
        )

    full_history = 0
    for step in job.steps:
        if not step.uses or "actions/checkout" not in step.uses.lower():
            continue
        if _with_dict(step).get("fetch-depth") == "0":
            full_history += 1
    if full_history:
        findings.append(
            _finding(
                "BC008",
                workflow.path,
                f"{full_history} checkout step(s) use fetch-depth 0 (full history).",
                job=job.id,
                key="fetch-depth",
                detail={"steps": full_history},
            )
        )

    if "macos" in job.runner_classes:
        findings.append(
            _finding(
                "BC010",
                workflow.path,
                "macOS runner detected; macOS minutes carry the largest billing "
                "multiplier.",
                job=job.id,
                key="macos",
                detail={"cost_usd": job.cost_usd},
            )
        )

    if "self-hosted" in job.runner_classes:
        findings.append(
            _finding(
                "BC015",
                workflow.path,
                "Self-hosted runner detected; GitHub-hosted minute cost is excluded "
                "from this estimate.",
                job=job.id,
                key="self-hosted",
            )
        )

    unknown_labels = sorted(
        {
            instance.runner_label
            for instance in job.instances
            if instance.runner_class == "unknown"
        }
    )
    if unknown_labels:
        findings.append(
            _finding(
                "BC016",
                workflow.path,
                "Unknown runner label(s) priced with the fallback rate: "
                + ", ".join(unknown_labels)
                + ".",
                job=job.id,
                key="runner",
                detail={"labels": unknown_labels},
            )
        )

    for step in job.steps:
        retry = (step.uses is not None and "retry" in step.uses.lower()) or (
            step.run is not None and script_has_retry(step.run)
        )
        if retry:
            findings.append(
                _finding(
                    "BC012",
                    workflow.path,
                    f"Step {step.index + 1} uses a retry mechanism; expected cost is "
                    f"multiplied by {config.budget.retry_multiplier:g}.",
                    job=job.id,
                    key=f"retry:{step.index}",
                    detail={"step": step.index + 1},
                )
            )
        if step.continue_on_error and step.duration_seconds >= 60:
            findings.append(
                _finding(
                    "BC013",
                    workflow.path,
                    f"Step {step.index + 1} is expensive and continue-on-error is "
                    "set.",
                    job=job.id,
                    key=f"continue-on-error:{step.index}",
                    detail={"step": step.index + 1},
                )
            )
        if step.uses and "actions/upload-artifact" in step.uses.lower():
            if "retention-days" not in _with_dict(step):
                findings.append(
                    _finding(
                        "BC014",
                        workflow.path,
                        f"Artifact upload step {step.index + 1} uses the default "
                        "retention period.",
                        job=job.id,
                        key=f"retention:{step.index}",
                        detail={"step": step.index + 1},
                    )
                )
    return findings


def evaluate_workflow(workflow: Workflow, config: Config) -> list[Finding]:
    """Evaluate every deterministic rule for one workflow."""

    findings = _trigger_rules(workflow, config)
    for job in workflow.jobs.values():
        findings.extend(_job_rules(workflow, job, config))
    graph = analyze_graph(workflow.jobs)
    for job_id in graph.cycles:
        findings.append(
            _finding(
                "BC031",
                workflow.path,
                "Job participates in a needs cycle: " + ", ".join(graph.cycles) + ".",
                job=job_id,
                key="cycle",
                detail={"members": list(graph.cycles)},
            )
        )
    for job_id, need in graph.unknown_needs:
        findings.append(
            _finding(
                "BC032",
                workflow.path,
                f"Job needs unknown job {need!r}.",
                job=job_id,
                key=f"need:{need}",
                detail={"need": need},
            )
        )
    return findings
