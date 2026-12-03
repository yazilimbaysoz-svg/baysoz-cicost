# Changelog — baysoz-cicost

All notable changes to this project are documented here.
The format follows Keep a Changelog and the project uses semantic versioning.

Baysöz Labs <baysozlabs@proton.me>

---

## [1.0.0] — 2026-12-03

### Added

- Production CLI `baysoz-cicost` and importable library `baysoz_cicost`.
- Hardened GitHub Actions workflow parser:
  - `SafeLoader` subclass with duplicate-key rejection,
  - GitHub-compatible YAML 1.2 boolean handling for `on`/`off`/`yes`/`no`,
  - 2 MB file ceiling and anchor/alias decoration limits,
  - symlink-escape prevention during discovery.
- Static `strategy.matrix` expansion with `include`, `exclude`, dynamic-matrix
  detection and a 4096-combination hard safety cap.
- Runner-class pricing model with Linux, Windows, macOS, self-hosted and unknown
  classes; per-label overrides and configurable multipliers.
- Deterministic cron frequency estimation over a fixed 2024–2027 calendar.
- Job dependency graph analysis: cycle detection, unknown `needs`, critical path
  and parallelism.
- Transparent duration heuristics with `[[durations]]` overrides and retry
  multiplier support.
- 20+ deterministic rules from `BC001` to `BC034` covering trigger duplication,
  concurrency, matrix explosion, path filters, caching, checkout depth,
  timeouts, expensive runners, schedules, retries, artifacts, self-hosted
  runners, unknown labels, `pull_request_target` duplication, cycles, cron and
  parse failures.
- Expiring waivers with `BC019` and unknown-waiver-rule warning `BC020`.
- Baseline JSON regression gate with global (`BC018`) and per-workflow (`BC021`)
  findings.
- Text, JSON, SARIF 2.1.0 and Markdown renderers with stable fingerprints.
- CLI flags: `--format`, `--output`, `--config`, `--baseline`, `--fail-on`,
  `--max-monthly-usd`, `--today`, `--list-rules`, `--explain`, `--quiet`,
  `--version`, `--help`.
- Enterprise documentation set: market research, architecture, plan, security,
  rules reference and this changelog.
- CI workflow running tests, Ruff `E,F,W,S,B`, Semgrep `p/default`, a self-audit
  and SARIF upload.
- MIT license with Baysöz Labs attribution.

### Security

- No network access, no subprocess execution and no credential handling.
- Control-character stripping for terminal and Markdown output.
- Strict config/baseline size and type validation.

---

## Unreleased

- Nothing yet.
