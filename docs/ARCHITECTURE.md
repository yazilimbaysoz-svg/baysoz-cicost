# Architecture — baysoz-cicost

**Owner:** Baysöz Labs <baysozlabs@proton.me>  
**Status:** v1.0.0  
**License:** MIT

---

## 1. Design principles

1. **Offline by construction.** No network calls, no credentials, no external
   services, no model inference. The only inputs are workflow files, an optional
   TOML config and an optional baseline JSON report.
2. **Model, do not measure.** Every duration, price and event frequency is an
   explicit assumption. Outputs carry the assumptions that produced them.
3. **Deterministic.** Same inputs, same bytes. Sort order, fingerprints and
   floating-point rounding are fixed. No timestamps appear in reports.
4. **Safe on untrusted input.** Workflow YAML is a hostile input class. Parsing
   is bounded and never constructs arbitrary objects.
5. **Explainable rules.** One rule identifier per concern, stable fingerprints,
   documented rationale and SARIF help URIs.

---

## 2. Component map

```text
                       +-----------------------------+
   CLI arguments ----> | cli.py                      |
                       | argparse, exit codes        |
                       +--------------+--------------+
                                      |
                                      v
                       +-----------------------------+
   .cicost.toml -----> | config.py                   |
                       | budgets, prices, waivers     |
                       +--------------+--------------+
                                      |
                                      v
   workflows/*.yml --> +-----------------------------+     +------------------+
   (untrusted)         | parser.py                   |     | heuristics.py    |
                       | hardened SafeLoader         +---->| durations,       |
                       | duplicate-key rejection     |     | cache/retry      |
                       | matrix expansion            |     | signal detection |
                       +--------------+--------------+     +------------------+
                                      |
                                      v
                       +-----------------------------+     +------------------+
                       | analysis.py                 |<--->| cron.py          |
                       | estimates, aggregation,     |     | schedule         |
                       | waivers, dedupe             |     | frequency        |
                       +----+------------------+-----+     +------------------+
                            |                  |
                            v                  v
                  +------------------+   +------------------+
                  | graph.py         |   | rules.py         |
                  | DAG, cycles,     |   | BC001..BC034     |
                  | critical path    |   |                  |
                  +------------------+   +------------------+
                            |                  |
                            +--------+---------+
                                     v
                       +-----------------------------+     +------------------+
                       | report.py                   |<--->| baseline.py      |
                       | text/json/sarif/markdown    |     | regression gate  |
                       +--------------+--------------+     +------------------+
                                      |
                                      v
                              stdout / --output
```

### Module responsibilities

| Module | Responsibility |
|---|---|
| `cli.py` | Argument parsing, config/baseline loading, output routing, exit codes. |
| `config.py` | TOML validation, default price tables, duration overrides, waivers. |
| `cron.py` | Five-field cron parsing and deterministic monthly frequency. |
| `parser.py` | File discovery, hardened YAML loading, normalization, matrix expansion. |
| `heuristics.py` | Transparent duration estimates and signal detection. |
| `graph.py` | `needs` DAG, cycle detection, critical path and parallelism. |
| `rules.py` | Cost/waste/reliability rule catalogue and evaluation. |
| `analysis.py` | Scan orchestration, aggregation, waiver application, dedupe. |
| `baseline.py` | JSON baseline loading and cost-regression findings. |
| `report.py` | Text, JSON, SARIF 2.1.0 and Markdown renderers. |
| `fingerprint.py` | Stable SHA-256-derived finding identifiers. |
| `model.py` | Immutable data contracts shared by all modules. |
| `version.py` | Version and Baysöz Labs attribution constants. |

---

## 3. Data flow

1. `discover_workflow_files()` resolves a file or directory. For a directory it
   prefers `.github/workflows`, rejects symlink escapes with
   `Path.is_relative_to`, and returns deterministic sorted order.
2. Each file is read with a 2 MB ceiling and decoded as strict UTF-8.
3. YAML is parsed with `GithubActionsLoader`, a `SafeLoader` subclass that:
   - rejects duplicate mapping keys,
   - treats `on`/`off`/`yes`/`no` as strings (GitHub YAML 1.2 behavior),
   - rejects documents with excessive anchor/alias decoration.
4. `normalize_workflow()` converts the document into `Workflow`, `Job`, `Step`
   and `MatrixInstance` objects. `strategy.matrix` is expanded statically, with
   `include`/`exclude` semantics and a hard 4096-combination cap.
5. Step durations are estimated by substring rules. Runner labels are resolved
   through matrix substitution and mapped to a `RunnerRate`.
6. `rules.evaluate_workflow()` emits findings. `graph.analyze_graph()` supplies
   cycles, unknown `needs` and critical path.
7. `analysis.run_scan()` aggregates monthly cost, applies waivers, merges
   baseline findings and deduplicates by rule/fingerprint/message.
8. `report.render()` serializes the result. `cli.main()` maps severity to the
   process exit code.

---

## 4. Estimation model

### 4.1 Job duration

```text
step_seconds   = estimate_step(uses, run) * (retry_multiplier if retry else 1)
job_seconds    = job_setup_seconds + sum(step_seconds)
raw_minutes    = ceil(job_seconds / 60)
billed_minutes = raw_minutes * runner_multiplier
cost_usd       = raw_minutes * runner_usd_per_minute
```

Durations are substring heuristics with explicit defaults (for example
`actions/checkout` = 20 s, `npm ci` = 90 s, `docker build` = 300 s). They are
overridable through `[[durations]]`. A per-step ceiling prevents runaway values.

### 4.2 Runner pricing

Default rates are illustrative platform defaults, not a billing promise:

| Class | Multiplier | USD/minute |
|---|---:|---:|
| Linux | 1x | 0.008 |
| Windows | 2x | 0.016 |
| macOS | 10x | 0.080 |
| Self-hosted | 0x (excluded) | 0.000 |
| Unknown | fallback | 0.008 |

Exact labels can override the class table. Prices and multipliers are always
reported in the assumptions block.

### 4.3 Schedule frequency

Cron expressions are parsed into five resolved value sets. The estimator walks
the fixed 2024-01-01 → 2027-12-31 calendar (1461 days, leap-year aware), counts
matching minutes and divides by 48 months. This avoids dependence on the wall
clock and makes scheduled-cost output reproducible.

### 4.4 Critical path and parallelism

For each job the wall clock is the longest matrix leg. The DAG is topologically
ordered with a heap for deterministic tie-breaking:

```text
finish(job) = wall(job) + max(finish(need) for need in needs)
critical    = max(finish.values())
parallelism = sum(raw_minutes) / (critical / 60)
```

Nodes in a cycle are excluded from the DAG order and reported as `BC031`.

### 4.5 Monthly projection

```text
monthly_cost = sum over workflows, events:
                 one_run_cost(workflow) * monthly_runs(event)
```

`monthly_runs` for `push`, `pull_request`, `merge_group`, `release` and similar
events is configurable and defaults to explicit assumed volumes. `schedule` is
derived from cron unless explicitly overridden.

---

## 5. Rule taxonomy

| Prefix range | Concern |
|---|---|
| `BC001`–`BC006` | Trigger duplication, concurrency, matrix bounds, path filters. |
| `BC007`–`BC010` | Cache, checkout depth, timeouts, expensive runners. |
| `BC011`–`BC017` | Schedules, retries, artifacts, self-hosted, unknown runners, PR target. |
| `BC018`–`BC021` | Baseline budget and per-workflow regressions, waivers. |
| `BC030`–`BC034` | Parse errors, graph cycles, unknown dependencies, cron, empty scans. |

A complete reference with anchors lives in `docs/RULES.md`.

---

## 6. Determinism and fingerprints

- Findings are sorted by `(workflow, job, rule, fingerprint, message)`.
- Deduplication uses `(rule, fingerprint, message)`.
- Fingerprints are `sha256(rule \x1f workflow \x1f job \x1f key)[:16]`.
  Absolute paths, timestamps and costs are never part of the fingerprint, so
  baselines remain stable across machines and CI runs.
- JSON and SARIF outputs use sorted keys and stable indentation.
- No wall-clock time is embedded in reports; `--today` only affects waiver expiry.

---

## 7. Security model

| Threat | Control |
|---|---|
| Arbitrary object deserialization | `SafeLoader` subclass; no Python tags. |
| Duplicate-key policy bypass | Custom mapping constructor raises `ParseError`. |
| YAML alias bombs | 2 MB file ceiling and anchor/alias decoration limit. |
| Deep nesting / recursion | `RecursionError` converted to `ParseError`. |
| Symlink escape during discovery | Resolved path must be relative to the scan base. |
| Matrix resource exhaustion | 4096 hard combination cap; configurable warning limit. |
| ReDoS in duration matching | Literal substring matching, never user-supplied regex. |
| Terminal escape injection | Control characters stripped from text/Markdown output. |
| Untrusted baseline/config | Size ceilings, strict type validation, schema check. |
| Network exfiltration | No network code, no subprocess execution, no credentials. |

See `SECURITY.md` for reporting and supported versions.

---

## 8. Output contracts

### JSON

Top-level keys: `schema` (`baysoz-cicost/1`), `tool`, `files_scanned`,
`monthly`, `workflows`, `findings`, `severity_counts`, `assumptions`, `errors`.
Consumers should pin the schema string and tolerate additive keys.

### SARIF

SARIF 2.1.0, one run, driver `baysoz-cicost` with `organization: "Baysöz Labs"`,
all rule metadata under `tool.driver.rules`, results with
`partialFingerprints["baysozCicost/v1"]`, invocation success based on parse
errors, and cost properties on the run.

### Exit codes

| Code | Meaning |
|---:|---|
| 0 | No finding at or above `--fail-on`, and no budget regression. |
| 1 | Gate failure: finding severity or baseline regression. |
| 2 | Usage, configuration, baseline or discovery error. |

---

## 9. Performance

- O(files × (jobs + matrix combinations + steps + edges)).
- Typical repository (≤ 50 workflows, ≤ 20 jobs each): < 1 s cold.
- Cron estimation walks 1461 days per scheduled workflow, independent of
  minute/hour sets, so even `* * * * *` is cheap.
- Hard caps bound worst-case memory: 2 MB per workflow, 4096 matrix rows.

---

## 10. Extension points

- Add a rule: define `RuleMeta` in `rules.py`, emit with a distinct
  fingerprint key, add a `docs/RULES.md` anchor and a test.
- Add a price table: extend `[runner_prices]`/`[class_prices]` or ship a config
  profile.
- Add a renderer: implement `to_<format>` in `report.py` and register it in
  `render()` and `formats()`.
- Add a baseline metric: extend JSON under an additive key and compare it in
  `baseline.py` without breaking `baysoz-cicost/1`.

---

Maintained by **Baysöz Labs** <baysozlabs@proton.me>.
