# baysoz-cicost

**Deterministic offline GitHub Actions CI cost, waste and reliability auditor.**

[![CI](https://github.com/yazilimbaysoz-svg/baysoz-cicost/actions/workflows/ci.yml/badge.svg)](https://github.com/yazilimbaysoz-svg/baysoz-cicost/actions/workflows/ci.yml)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-3776AB.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![SARIF 2.1.0](https://img.shields.io/badge/SARIF-2.1.0-blue.svg)](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)
[![Ruff](https://img.shields.io/badge/lint-ruff-46a2f1.svg)](https://github.com/astral-sh/ruff)
[![Semgrep](https://img.shields.io/badge/security-semgrep-4b45a1.svg)](https://semgrep.dev/)

> Maintained by **Baysöz Labs** <baysozlabs@proton.me> · MIT licensed ·
> [devops-platform division](https://github.com/yazilimbaysoz-svg)

`baysoz-cicost` statically models a GitHub Actions workflow graph — triggers,
matrix expansion, runner classes, caches, retries, schedules and `needs` DAGs —
and produces a deterministic cost, waste and reliability report with a baseline
regression gate. It is offline by design: no network, no cloud credentials, no
model calls, one runtime dependency (`PyYAML`).

**Model, do not measure.** Every price, duration and monthly event volume is an
explicit, configurable assumption printed with the result.

---

## Why this exists

CI correctness and security are well served by `actionlint`, `zizmor` and
`ghalint`. CI *cost governance* is not. Platform teams still discover matrix
explosions, duplicate `push`/`pull_request` runs, missing concurrency, uncached
installs and heavy scheduled sweeps after the invoice arrives.

`baysoz-cicost` brings the same deterministic, SARIF-friendly, offline discipline
used by the Baysöz conformance-oracle portfolio to CI cost:

- static matrix expansion with a hard safety cap,
- runner price and multiplier model (Linux/Windows/macOS/self-hosted),
- cron-derived monthly schedule frequency,
- DAG critical path and parallelism,
- stable finding fingerprints and expiring waivers,
- baseline JSON cost-regression gate,
- text, JSON, SARIF 2.1.0 and Markdown output.

Read the deep rationale in [`docs/MARKET_RESEARCH.md`](docs/MARKET_RESEARCH.md)
and the design in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Install

Requires Python 3.13+.

```bash
# Directly from GitHub (PyPI publication is planned, not yet available)
uv tool install "git+https://github.com/yazilimbaysoz-svg/baysoz-cicost"

# Or from a clone
git clone https://github.com/yazilimbaysoz-svg/baysoz-cicost
cd baysoz-cicost
uv venv
uv pip install -e .
```

From source with development gates:

```bash
uv venv
uv pip install -e .
uv pip install pytest
uv run pytest -q
ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

---

## Quick start

```bash
# Auto-detect .github/workflows in the current repository
baysoz-cicost

# Explicit path
baysoz-cicost .github/workflows

# Machine-readable artifacts
baysoz-cicost .github/workflows --format sarif --output baysoz-cicost.sarif
baysoz-cicost .github/workflows --format json  --output cicost.json

# Gate against a saved baseline
baysoz-cicost .github/workflows --baseline cicost-baseline.json --fail-on warning

# Inspect the rule catalogue
baysoz-cicost --list-rules
baysoz-cicost --explain BC007
```

### Real CLI output

Run against a workflow with a four-leg Linux/macOS matrix, an unfiltered
`push` + `pull_request` trigger, a daily schedule, uncached `pip install`, a
missing timeout and an artifact upload:

```text
$ baysoz-cicost .github/workflows --fail-on none

baysoz-cicost 1.0.0 — Baysöz Labs <baysozlabs@proton.me>
Scanned 1 workflow file(s)

MONTHLY ESTIMATE
  Total: $251.13 (31,391.56 billed minutes)
  pull_request         $    152.00   (200 workflow runs/month)
  push                 $     76.00   (100 workflow runs/month)
  schedule             $     23.13   (30.4375 workflow runs/month)

WORKFLOW BREAKDOWN
  ci.yml  one run $0.76 | 95 billed min | 9.67 min critical path | x2.3793 parallelism | $251.13/month
    - test: $0.70/run, 4 instance(s), linux, macos
    - package: $0.06/run, 1 instance(s), linux

FINDINGS (0 error, 6 warning, 4 info)
  [WARNING] BC001 ci.yml — push and pull_request both trigger this workflow without a push branch allow-list; modelled duplicate cost is $152.00/month.
            fingerprint 7378636de5d5b24d
  [WARNING] BC002 ci.yml — Superseded runs are not cancelled (no concurrency group); rapid pushes can queue obsolete runs.
            fingerprint 4d21ab6aa14538da
  [INFO   ] BC006 ci.yml — No paths or paths-ignore filter on: pull_request, push; documentation-only changes run the full workflow.
            fingerprint 5f358c2e84d28d72
  [WARNING] BC009 ci.yml:package — Job has no timeout-minutes; a hung step can run to the platform maximum.
            fingerprint b74704c34215b819
  [INFO   ] BC014 ci.yml:package — Artifact upload step 3 uses the default retention period.
            fingerprint cb7d1815c0e4609f
  [WARNING] BC003 ci.yml:test — Matrix has 4 legs with fail-fast disabled; failing legs do not stop the remaining work.
            fingerprint 68ddde3a82144bb3
  [WARNING] BC007 ci.yml:test — Dependency installation/build detected without a cache: pip install.
            fingerprint 76738c151b04b34b
  [INFO   ] BC008 ci.yml:test — 1 checkout step(s) use fetch-depth 0 (full history).
            fingerprint b3df79d3973849fa
  [WARNING] BC009 ci.yml:test — Job has no timeout-minutes; a hung step can run to the platform maximum.
            fingerprint 9101543b577304c9
  [INFO   ] BC010 ci.yml:test — macOS runner detected; macOS minutes carry the largest billing multiplier.
            fingerprint 8549d77e7078b719

ASSUMPTIONS
  - Runner prices and multipliers are modelled defaults; verify them against current GitHub billing before making financial decisions.
  - Monthly event volumes are assumptions, not measurements: merge_group=100, pull_request=200, pull_request_target=200, push=100, release=5, workflow_call=0, workflow_dispatch=0.
  - Scheduled workflow frequency is averaged over the fixed 2024-2027 calendar window and divided by 48 months.
  - Step durations are transparent substring heuristics; override them with [[durations]] entries in the configuration file.
  - Each matrix leg is billed as a separate job, rounded up to a whole minute.
  - Self-hosted runners are excluded from GitHub-hosted minute estimates.
```

---

## Architecture

```text
workflows/*.yml ──► parser.py ──► matrix + runner + step model
                       │
                       ├─► heuristics.py   durations, cache/retry signals
                       ├─► cron.py         schedule frequency
                       ├─► graph.py        needs DAG, cycles, critical path
                       └─► rules.py        BC001..BC034
                                 │
                                 ▼
                        analysis.py  (estimates, waivers, dedupe)
                          │                    │
                          ▼                    ▼
                     baseline.py          report.py
                  (cost regression)  text / JSON / SARIF / Markdown
                                 │
                                 ▼
                         cli.py (exit codes)
```

Key invariants:

- **Offline:** no network, no subprocess, no credentials.
- **Safe:** `SafeLoader` subclass, duplicate-key rejection, 2 MB file limit,
  anchor/alias guard, symlink-escape prevention, 4096 matrix cap.
- **Deterministic:** sorted findings, stable SHA-256 fingerprints, no embedded
  timestamps.
- **Explainable:** assumptions always travel with the numbers.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for formulas and the full
security model.

---

## Rule catalogue

26 deterministic rules across triggers, matrices, runners, caches, schedules,
retries, artifacts, timeouts, graph structure and budgets. Highlights:

| Rule | Severity | What it catches |
|---|---|---|
| BC001 | warning | duplicate `push` + `pull_request` execution |
| BC002 | warning | missing `concurrency.cancel-in-progress` |
| BC003 | warning | matrix `fail-fast: false` |
| BC005 | error | matrix expansion above budget |
| BC007 | warning | dependency install/build without cache |
| BC009 | warning | job without `timeout-minutes` |
| BC010 | info | macOS runner billing multiplier |
| BC011 | warning | heavy scheduled workload |
| BC016 | warning | unpriced/unknown runner label |
| BC018 | error | monthly cost budget regression |
| BC019 | warning | expired cost waiver |
| BC031 | error | `needs` cycle |

The full reference with anchors: [`docs/RULES.md`](docs/RULES.md).

---

## Configuration

Create `.cicost.toml` and pass `--config .cicost.toml`.

```toml
[budget]
max_monthly_usd = 150.0
max_cost_increase_pct = 8.0
max_matrix_combinations = 128
schedule_warn_monthly_usd = 20.0
retry_multiplier = 3.0

[monthly_events]
push = 60
pull_request = 180
merge_group = 40

# Override class defaults (USD per minute).
[class_prices]
linux = 0.008
windows = 0.016
macos = 0.08

# Or price a specific custom label.
[runner_prices]
"ubuntu-latest-8-core" = 0.032

# Replace or add duration heuristics (literal, case-insensitive substrings).
[[durations]]
pattern = "pnpm install"
seconds = 45

# Suppress a finding until a date. Expired waivers reactivate the finding.
[[waivers]]
rule = "BC008"
workflow = "docs.yml"
job = "build"
expires = "2027-06-30"
reason = "Monorepo history required for generated API docs"
```

---

## CI integration

```yaml
name: ci-cost
on: [pull_request]
permissions:
  contents: read
  security-events: write
jobs:
  cicost:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683  # v4.2.2
      - run: pip install "git+https://github.com/yazilimbaysoz-svg/baysoz-cicost@main"
      - run: baysoz-cicost .github/workflows --format sarif --output cicost.sarif --fail-on warning
      - uses: github/codeql-action/upload-sarif@b56ba49b26e50535fa1e7f7db0f4f7b4bf65d80d  # v3.28.10
        if: always()
        with:
          sarif_file: cicost.sarif
          category: baysoz-cicost
```

Store a JSON report from `main` as an artifact and pass it with `--baseline` on
pull requests to gate cost regressions.

---

## Library usage

```python
from pathlib import Path
from baysoz_cicost import Config, run_scan, to_sarif

result = run_scan(Path(".github/workflows"), Config())
print(f"modelled monthly cost: ${result.monthly_cost_usd:,.2f}")
for finding in result.findings:
    print(finding.rule, finding.severity, finding.workflow, finding.message)

Path("cicost.sarif").write_text(to_sarif(result), encoding="utf-8")
```

`run_scan` accepts an optional `baseline` dictionary and a `today` date for
deterministic waiver testing. All model objects are frozen dataclasses.

---

## Exit codes

| Code | Meaning |
|---:|---|
| 0 | Pass: no finding at or above `--fail-on`, no budget regression |
| 1 | Gate failure |
| 2 | Usage, configuration, baseline or discovery error |

---

## Security

The parser treats workflow YAML as hostile input. See [`SECURITY.md`](SECURITY.md)
for the threat model and reporting process (baysozlabs@proton.me). The project
runs with no network access and no repository write scope.

---

## Documentation

- [`docs/MARKET_RESEARCH.md`](docs/MARKET_RESEARCH.md) — ecosystem evidence and gap
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — components, formulas, security
- [`docs/RULES.md`](docs/RULES.md) — complete rule reference
- [`PLAN.md`](PLAN.md) — roadmap and release criteria
- [`CHANGELOG.md`](CHANGELOG.md) — version history
- [`SECURITY.md`](SECURITY.md) — vulnerability disclosure

---

## License

MIT © 2026 **Baysöz Labs** <baysozlabs@proton.me>. See [`LICENSE`](LICENSE).
