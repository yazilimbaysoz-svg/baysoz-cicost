# Market Research — CI Cost and Waste Governance

**Owner:** Baysöz Labs <baysozlabs@proton.me>  
**Division:** devops-platform  
**Research date:** 2026-12-03  
**Decision:** build `baysoz-cicost`, a deterministic offline GitHub Actions CI
cost, waste and reliability auditor with a baseline regression gate.

---

## 1. Executive summary

GitHub Actions is now a first-class compute platform with usage-based billing,
hosted-runner multipliers, matrix expansion and scheduled automation. Teams can
reason about correctness with `actionlint`, `zizmor` and `ghalint`, but they
still lack a deterministic, offline, machine-readable **cost and waste budget**
for the workflow graph itself.

`baysoz-cicost` fills that gap. It statically models triggers, matrix expansion,
runner classes, concurrency, dependency graphs, caches, retries and schedules,
then emits text, JSON, Markdown and SARIF 2.1.0. It never calls the network,
never calls a model, and never needs cluster or cloud credentials.

The product is deliberately a **model, not a meter**. Every price, duration and
monthly event volume is explicit, configurable and printed alongside the result
so that a platform team can audit the arithmetic instead of trusting a black box.

---

## 2. Method and evidence

The selection process combined the Baysöz portfolio inventory with live GitHub
ecosystem searches performed on 2026-12-03.

Commands used (representative):

```bash
gh search repos --topic devops --sort stars --order desc --limit 20
gh search repos --topic supply-chain-security --sort stars --order desc --limit 8
gh search repos "kubernetes CLI" --sort stars --order desc --limit 8
gh search repos "github actions linter" --sort stars --order desc --limit 6
gh search repos "github actions security audit" --sort stars --order desc --limit 6
gh search issues "github actions cost" --state open --limit 6
gh search issues "github actions cache" --state open --limit 6
gh search issues "terraform provider lock" --state open --limit 6
gh search issues "github actions workflow permissions" --state open --limit 6
```

Observed ecosystem signals:

- High-signal CI correctness tools are established and crowded:
  `actionlint`, `zizmor`, `suzuki-shunsuke/ghalint`, plus many small
  "GitHub Actions security audit" repositories.
- Open issues repeatedly describe CI cost and CI hygiene pain: scheduled sweeps
  described as the largest Actions cost, cost-minutes spikes, ineffective
  Actions caches, and organisation-wide workflow-permission hardening. These
  appeared in public repositories including `paritytech/trinity-user-agents`,
  `verJSON/.github`, `wearefrank/ladybug`, `ollama/ollama`,
  `stride3d/stride`, `rust-lang/infra-team` and `inference-gateway/operator`.
- No dominant open-source tool was found that combines static matrix expansion,
  runner-price modelling, schedule-frequency estimation, critical-path analysis
  and a deterministic baseline cost gate in one offline binary.

This is a **demand signal**, not a claim that those repositories endorse this
project. The observations are public and were retrieved with `gh search`.

### Existing Baysöz portfolio adjacency

`/home/runner/work/_temp/existing-repos.json` contains a large family of offline
conformance oracles (RBAC, OCI, CEL, SPF/DMARC, OTel, JOSE, MCP, etc.). The
portfolio already covers supply-chain provenance (`baysoz-provenancegate`),
Actions dependency locking (`baysoz-actionlock`), OIDC trust (`baysoz-oidclattice`)
and cache-key deception (`baysoz-cachedeception`).

None of those projects answer: *"What will this workflow graph cost per month,
what is wasted, and did this pull request make it worse?"* `baysoz-cicost`
occupies that adjacent, unserved niche without duplicating an existing oracle.

---

## 3. Market gap

| Capability | actionlint | zizmor | ghalint | baysoz-cicost |
|---|---|---|---|---|
| Workflow syntax and expression lint | Yes | Partial | Partial | Not the focus |
| Security policy for permissions/pinning | Partial | Yes | Yes | Adjacent rules only |
| Static matrix expansion with DAG model | No | No | No | **Yes** |
| Runner-class price model and multipliers | No | No | No | **Yes** |
| Cron-derived monthly schedule cost | No | No | No | **Yes** |
| Critical path and parallelism estimate | No | No | No | **Yes** |
| Baseline cost-regression gate | No | No | No | **Yes** |
| Expiring cost waivers | No | No | No | **Yes** |
| SARIF + JSON + Markdown + text | Partial | Partial | Partial | **Yes** |
| Offline, no credentials, no model calls | Yes | Yes | Yes | **Yes** |

The gap is not "lint YAML". The gap is **financial and architectural feedback on
the CI graph** with reproducible, reviewable evidence.

---

## 4. Target users and jobs to be done

1. **Platform engineering teams** own a shared `.github/workflows` directory used
   by dozens of product teams. They need a budget gate that runs on every pull
   request without cloud credentials.
2. **FinOps and engineering leadership** need a defensible monthly estimate that
   exposes assumptions instead of a vendor dashboard screenshot.
3. **Release engineers** need to see whether a matrix change turned a five-minute
   job into forty-five minutes of wall-clock burn.
4. **Security reviewers** need an offline artifact they can attach to SARIF code
   scanning without granting a scanner repository write access.

Jobs to be done:

- *When a pull request adds a matrix leg or a scheduled sweep, I want to know the
  modelled monthly delta before merge.*
- *When a workflow is noisy and slow, I want a ranked list of waste with stable
  fingerprints so I can waive consciously and expire the waiver.*
- *When leadership asks why CI costs changed, I want deterministic JSON that
  another tool can diff.*

---

## 5. Why this stack

- **Python 3.13** is already the language of the Baysöz offline-oracle portfolio.
  It offers strong typing, `tomllib`, fast startup for a CLI, and wide CI
  availability. The package is `uv`-first for reproducible environments.
- **PyYAML 6** is the only runtime dependency. It is mature, audited and
  sufficient for GitHub Actions YAML. No HTTP client, no cloud SDK, no database.
- **SARIF 2.1.0** integrates with GitHub code scanning, Azure DevOps and other
  security dashboards without custom plumbing.
- **TOML configuration** keeps budgets, price tables, duration overrides and
  waivers in one reviewable file.
- **Zero heavy services, zero local LLMs.** The tool must run in an air-gapped
  CI runner in under a second on a normal repository.

---

## 6. Competitive and substitution risks

| Risk | Mitigation |
|---|---|
| GitHub changes hosted-runner pricing | Every price and multiplier is configured in TOML and printed in assumptions. |
| Teams already use `actionlint`/`zizmor` | Position as complementary: cost gate, not another lint clone. Rules are cost/waste focused. |
| Estimates are perceived as inaccurate | Clearly label all output as modelled; expose the formula, config and assumptions; ship a baseline diff instead of one-off absolute truth. |
| Matrix/monorepo scale | Hard safety caps on matrix combinations and file size; deterministic DAG algorithms; no network. |
| Vendor lock-in | MIT license, standard Python packaging, SARIF/JSON outputs, no proprietary service. |

---

## 7. Success criteria for v1.0

- Zero-defect gates: pytest, Ruff `E,F,W,S,B`, Semgrep `p/default`.
- At least 20 deterministic rules covering triggers, matrices, runners, caches,
  schedules, retries, artifacts, timeouts, graph cycles and budgets.
- Stable fingerprints and an expiring-waiver workflow.
- SARIF accepted by code scanning; JSON baseline usable as a CI artifact.
- Live adversarial validation with hostile YAML, matrix bombs, cycles, invalid
  cron expressions, symlink escape attempts and duplicate keys.
- Public release under `yazilimbaysoz-svg/baysoz-cicost` with topics that make
  the niche discoverable.

---

## 8. Non-goals

- Real-time billing reconciliation against the GitHub API.
- Predicting wall-clock durations from historical run telemetry.
- Replacing security linters such as `zizmor` or `actionlint`.
- Executing, sandboxing or fetching Actions.
- Multi-CI-provider billing (GitLab, CircleCI, Buildkite) in v1.0.

---

## 9. Attribution

This research and the resulting product are maintained by **Baysöz Labs**
<baysozlabs@proton.me> as part of the devops-platform division. The project is
MIT licensed and intentionally vendor-neutral.
