# Rule Reference — baysoz-cicost

**Owner:** Baysöz Labs <baysozlabs@proton.me>  
**Schema:** rule IDs are stable; fingerprints are derived from rule + workflow +
job + key. Renaming a rule is a breaking change.

Every rule is deterministic and offline. Severity is part of the rule metadata
and is reflected in SARIF `level` (`error` → `error`, `warning` → `warning`,
`info` → `note`).

---

## Summary

| Rule | Severity | Title |
|---|---|---|
| BC001 | warning | Duplicate push and pull_request execution |
| BC002 | warning | Missing concurrency cancellation |
| BC003 | warning | Matrix fail-fast disabled |
| BC004 | warning | Opaque dynamic matrix |
| BC005 | error | Matrix explosion |
| BC006 | info | Missing path filters |
| BC007 | warning | Missing dependency cache |
| BC008 | info | Full-history checkout |
| BC009 | warning | Missing job timeout |
| BC010 | info | Expensive runner class |
| BC011 | warning | Heavy scheduled workload |
| BC012 | warning | Retry loop multiplier |
| BC013 | info | Continue-on-error on expensive step |
| BC014 | info | Artifact retention default |
| BC015 | info | Self-hosted runner cost excluded |
| BC016 | warning | Unknown runner label |
| BC017 | warning | pull_request_target duplication |
| BC018 | error | Monthly cost budget regression |
| BC019 | warning | Expired waiver |
| BC020 | warning | Unknown waiver rule |
| BC021 | warning | Per-workflow cost regression |
| BC030 | error | Workflow parse error |
| BC031 | error | Job dependency cycle |
| BC032 | warning | Unknown job dependency |
| BC033 | warning | Invalid cron expression |
| BC034 | info | No workflow files found |

---

### BC001

**Duplicate push and pull_request execution**

A workflow with an unfiltered `push` trigger and a `pull_request` trigger runs
twice for every pull-request commit. The finding reports the modelled duplicate
monthly cost using the configured pull-request volume.

**Fix:** add a `branches` allow-list to `push`, or run the pull-request path only.

### BC002

**Missing concurrency cancellation**

Pull-request, push, merge-queue or `pull_request_target` workflows without
`concurrency.cancel-in-progress` let superseded commits finish. Rapid pushes
queue obsolete work.

**Fix:** add a concurrency group keyed on `github.ref`/`github.head_ref` with
`cancel-in-progress: true`.

### BC003

**Matrix fail-fast disabled**

A multi-leg matrix with `strategy.fail-fast: false` continues every leg after a
failure. This is sometimes intentional for coverage, but it must be a conscious
cost decision.

### BC004

**Opaque dynamic matrix**

The matrix is non-scalar or computed at runtime (for example `fromJSON`). The tool
cannot statically bound the cost and marks the job for review.

### BC005

**Matrix explosion**

The expanded matrix exceeds `budget.max_matrix_combinations` (default 256).
A hard safety cap of 4096 prevents unbounded expansion. This is an error because
a single pull request can spawn thousands of billed jobs.

### BC006

**Missing path filters**

`push` or `pull_request` runs for documentation-only changes because no `paths` or
`paths-ignore` filter exists. Informational to avoid blocking existing repos.

### BC007

**Missing dependency cache**

A job runs install/build commands (`npm ci`, `pip install`, `cargo build`,
`go mod download`, etc.) without an `actions/cache` step or a setup action cache
input. Caches reduce both cost and wall time.

### BC008

**Full-history checkout**

`actions/checkout` uses `fetch-depth: 0` when a shallow clone would suffice.

### BC009

**Missing job timeout**

A job has no `timeout-minutes`. A hung step can consume the platform maximum.

### BC010

**Expensive runner class**

A macOS runner is used. macOS minutes carry the largest default billing
multiplier; confirm the job genuinely requires it.

### BC011

**Heavy scheduled workload**

A scheduled workflow's modelled monthly cost exceeds
`budget.schedule_warn_monthly_usd` (default $25). Scheduled sweeps are a common
source of unnoticed spend.

### BC012

**Retry loop multiplier**

A step uses a retry action or a shell retry loop. The estimate multiplies the
step by `budget.retry_multiplier` (default 3) to reflect expected attempts.

### BC013

**Continue-on-error on expensive step**

An expensive step (≥ 60 modelled seconds) has `continue-on-error: true`, which
can hide waste and force reruns.

### BC014

**Artifact retention default**

`actions/upload-artifact` omits `retention-days`, so the default retention
period applies to stored artifacts.

### BC015

**Self-hosted runner cost excluded**

Self-hosted runners are not billed by GitHub. The model reports zero hosted
minutes and does not attempt to price the underlying infrastructure.

### BC016

**Unknown runner label**

A runner label cannot be mapped to a price table. The estimate uses the unknown
fallback and the finding asks for an explicit price.

### BC017

**pull_request_target duplication**

Both `pull_request_target` and `pull_request` trigger the workflow. The same
event stream can consume two runs. This is also a security-sensitive pattern;
review trust boundaries separately.

### BC018

**Monthly cost budget regression**

The modelled monthly cost exceeds either `budget.max_monthly_usd` or the supplied
baseline by more than `budget.max_cost_increase_pct`. Requires `--baseline`.

### BC019

**Expired waiver**

A waiver matched a finding but its `expires` date is before the reference date.
The underlying finding is active again.

### BC020

**Unknown waiver rule**

A `[[waivers]]` entry names a rule that does not exist. The waiver cannot match
anything and is reported for cleanup.

### BC021

**Per-workflow cost regression**

A single workflow's modelled monthly cost rose above the baseline threshold by at
least $1. Requires `--baseline`.

### BC030

**Workflow parse error**

A workflow is unreadable, exceeds safety limits, contains duplicate keys or is
invalid YAML. The scan continues with remaining files.

### BC031

**Job dependency cycle**

The `needs` graph contains a cycle and cannot be scheduled as declared. One
finding is emitted per job in the cycle.

### BC032

**Unknown job dependency**

A `needs` entry references a job that does not exist.

### BC033

**Invalid cron expression**

A `schedule.cron` value is invalid or unsupported. Its frequency cannot be
estimated and contributes zero monthly schedule cost.

### BC034

**No workflow files found**

The scan path contained no `.yml` or `.yaml` files. Informational; the process
still exits successfully unless another finding or gate fails.

---

Maintained by **Baysöz Labs** <baysozlabs@proton.me>.
