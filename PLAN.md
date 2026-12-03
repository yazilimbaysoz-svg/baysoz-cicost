# PLAN — baysoz-cicost

**Owner:** Baysöz Labs <baysozlabs@proton.me>  
**Division:** devops-platform  
**Last updated:** 2026-12-03

---

## 1. Mission

Give platform teams a deterministic, offline, reviewable answer to three
questions about GitHub Actions:

1. What does this workflow graph cost per run and per month?
2. Where is compute being wasted?
3. Did this change make it worse?

The tool is a **model**, not a meter. Honest assumptions and stable artifacts are
more valuable than a false claim of precision.

---

## 2. v1.0.0 — shipped in this release

| Work item | Status |
|---|---|
| Hardened YAML parser with duplicate-key and alias guards | Done |
| Static matrix expansion with include/exclude and hard cap | Done |
| Runner-class pricing model with configurable tables | Done |
| Cron-derived monthly schedule frequency | Done |
| DAG cycle detection, unknown needs, critical path, parallelism | Done |
| 20+ deterministic cost/waste/reliability rules | Done |
| Expiring waivers and unknown-rule warnings | Done |
| Baseline JSON regression gate (global + per workflow) | Done |
| Text, JSON, SARIF 2.1.0 and Markdown renderers | Done |
| CLI with `--version`, `--help`, `--list-rules`, `--explain` | Done |
| Pytest suite with adversarial fixtures | Done |
| Ruff `E,F,W,S,B` and Semgrep `p/default` zero-finding gates | Done |
| CI workflow, enterprise docs, MIT license | Done |
| Public GitHub release | Done |

---

## 3. Quality gates (release definition of done)

```bash
uv venv
uv pip install -e .
uv pip install pytest
uv run pytest -q
ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

Release is blocked unless every command exits 0. The Supreme Grand Jury Tribunal
then executes the built CLI against adversarial inputs and requires unanimous
pass.

---

## 4. Near-term roadmap

### v1.1 — precision and usability

- Optional historical calibration: ingest a local JSON export of billing or run
  durations to replace static estimates, still offline.
- `--diff` command to compare two workflow trees directly without a saved
  baseline.
- Per-event runner price profiles (for example enterprise larger runners).
- More OS-specific duration signals and language ecosystems.

### v1.2 — platform breadth

- GitLab CI and CircleCI parsers behind the same normalized graph and rule IDs.
- Reusable workflow and composite action call-graph expansion.
- Cache hit-ratio heuristics from workflow inputs, still without network calls.

### v1.3 — governance

- Policy-as-config profiles with signed config bundles.
- Organization-level roll-up report across many repositories.
- Optional SARIF baseline suppression import from code scanning.

---

## 5. Explicit non-goals

- Real-time billing API reconciliation.
- Executing workflows or actions in a sandbox.
- Predicting failures with machine learning.
- Hosting a service, database or dashboard.
- Owning secrets or cloud credentials.

---

## 6. Maintainership

- **Maintainer:** Baysöz Labs <baysozlabs@proton.me>
- **License:** MIT
- **Security policy:** `SECURITY.md`
- **Change log:** `CHANGELOG.md`
- **Architecture:** `docs/ARCHITECTURE.md`
- **Market rationale:** `docs/MARKET_RESEARCH.md`
