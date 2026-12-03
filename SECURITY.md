# Security Policy — baysoz-cicost

**Maintainer:** Baysöz Labs <baysozlabs@proton.me>  
**Project:** https://github.com/yazilimbaysoz-svg/baysoz-cicost

---

## Supported versions

| Version | Supported |
|---|---|
| 1.x | Yes |
| < 1.0 | No |

Security fixes are released on the latest 1.x line. There are no long-term
support branches in v1.

---

## Reporting a vulnerability

Email **baysozlabs@proton.me** with the subject prefix `[SECURITY] baysoz-cicost`.
Please include:

- affected version and Python version,
- a minimal reproducer (workflow YAML, config, command line),
- observed impact and whether untrusted input is required,
- any suggested remediation.

Do **not** open a public issue before coordination. We aim to acknowledge within
72 hours and to provide a remediation plan within 10 business days. Credit is
offered unless you request anonymity.

---

## Threat model

`baysoz-cicost` is designed to run in CI on untrusted pull-request content. The
primary assets are the CI runner, the repository token, and the integrity of the
gate result.

### In scope

1. **YAML deserialization.** Workflow files may attempt arbitrary Python object
   construction. Mitigation: `SafeLoader` subclass only; no custom Python tags.
2. **Duplicate-key policy bypass.** A workflow may declare the same key twice to
   hide a dangerous or expensive setting from reviewers. Mitigation: the loader
   rejects duplicate mapping keys with `ParseError`.
3. **YAML alias bombs / resource exhaustion.** Mitigation: 2 MB per-file ceiling,
   5000 anchor/alias decoration limit, 4096 matrix-combination hard cap,
   `RecursionError` conversion.
4. **Symlink escape.** A workflow path may point outside the scan root.
   Mitigation: resolved paths must be relative to the resolved base directory.
5. **Terminal escape injection.** Workflow and job names may contain control
   characters. Mitigation: control characters are stripped from text and
   Markdown renderers; JSON/SARIF are escaped by their serializers.
6. **ReDoS.** Duration matching is literal substring matching. User config never
   becomes a regular expression.
7. **Malicious baselines/configs.** Mitigation: size ceilings, strict schema and
   type validation, no code execution.
8. **SARIF/JSON injection.** Values are emitted through a JSON serializer; text
   and Markdown are sanitized. No string concatenation into HTML.
9. **Supply chain.** One runtime dependency (`PyYAML`). CI installs via `uv` and
   pins actions to maintained major tags.

### Out of scope

- Vulnerabilities in GitHub itself or in hosted-runner billing.
- Accuracy of modelled prices or durations; these are documented assumptions.
- Denial of service through a deliberately enormous number of workflow files;
  runners should apply repository-level limits.
- Compromise of the CI runner before the tool executes.
- Secrets: the tool never reads, prints or stores secrets.

---

## Secure operating guidance

- Run with a read-only repository token and `permissions: contents: read`.
- Do not pass untrusted baseline files across trust boundaries.
- Pin the tool version in CI and review price-table changes like code.
- Treat SARIF output as data, not as trusted HTML.
- Keep `PyYAML` current; Dependabot/Renovate is recommended.

---

## Disclosure timeline

1. Acknowledgement within 72 hours.
2. Triage and severity assignment within 10 business days.
3. Fix and coordinated release.
4. Public advisory after a patched version is available.

Maintained by **Baysöz Labs** <baysozlabs@proton.me>.
