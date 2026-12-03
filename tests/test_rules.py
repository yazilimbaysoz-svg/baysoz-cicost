"""Tests for the deterministic cost and waste rules.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from baysoz_cicost.config import parse_config

from conftest import rules


def test_duplicate_push_and_pull_request(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: [push, pull_request]
        jobs:
          build:
            runs-on: ubuntu-latest
            steps:
              - run: echo hi
        """
    )
    result = scan_env.scan()
    assert "BC001" in rules(result)
    assert "BC002" in rules(result)
    assert "BC006" in rules(result)


def test_branch_filter_avoids_duplicate_finding(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on:
          push:
            branches: [main]
          pull_request:
        concurrency:
          group: ci-${{ github.ref }}
          cancel-in-progress: true
        jobs:
          build:
            runs-on: ubuntu-latest
            steps:
              - run: echo hi
        """
    )
    result = scan_env.scan()
    assert "BC001" not in rules(result)
    assert "BC002" not in rules(result)


def test_matrix_fail_fast_disabled(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            strategy:
              fail-fast: false
              matrix:
                node: [20, 22]
            steps:
              - run: echo hi
        """
    )
    assert "BC003" in rules(scan_env.scan())


def test_opaque_dynamic_matrix(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            strategy:
              matrix:
                os: ${{ fromJSON(needs.setup.outputs.matrix) }}
            steps:
              - run: echo hi
        """
    )
    assert "BC004" in rules(scan_env.scan())


def test_matrix_explosion(scan_env) -> None:
    config = parse_config("[budget]\nmax_matrix_combinations = 2\n")
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            strategy:
              matrix:
                a: [1, 2, 3]
                b: [1, 2]
            steps:
              - run: echo hi
        """
    )
    result = scan_env.scan(config)
    assert "BC005" in rules(result)
    assert "BC004" not in rules(result)


def test_missing_cache(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - uses: actions/checkout@v4
              - run: npm ci
              - run: npm test
        """
    )
    assert "BC007" in rules(scan_env.scan())


def test_cache_input_satisfies_cache_rule(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - uses: actions/checkout@v4
              - uses: actions/setup-node@v4
                with:
                  node-version: 22
                  cache: npm
              - run: npm ci
        """
    )
    assert "BC007" not in rules(scan_env.scan())


def test_partial_cache_key_satisfies_cache_rule(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - uses: astral-sh/setup-uv@v5
                with:
                  enable-cache: true
              - run: uv sync
        """
    )
    assert "BC007" not in rules(scan_env.scan())


def test_full_history_checkout(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - uses: actions/checkout@v4
                with:
                  fetch-depth: 0
              - run: echo hi
        """
    )
    assert "BC008" in rules(scan_env.scan())


def test_missing_timeout(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            steps:
              - run: echo hi
        """
    )
    assert "BC009" in rules(scan_env.scan())


def test_expensive_macos_runner(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: macos-latest
            timeout-minutes: 10
            steps:
              - run: echo hi
        """
    )
    assert "BC010" in rules(scan_env.scan())


def test_heavy_schedule(scan_env) -> None:
    config = parse_config("[budget]\nschedule_warn_monthly_usd = 0.01\n")
    scan_env.write(
        """
        name: nightly
        on:
          schedule:
            - cron: "0 * * * *"
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 60
            steps:
              - run: docker build -t app .
        """
    )
    assert "BC011" in rules(scan_env.scan(config))


def test_retry_multiplier(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - uses: nick-invision/retry@v3
        """
    )
    assert "BC012" in rules(scan_env.scan())


def test_continue_on_error_expensive(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - run: npm test
                continue-on-error: true
        """
    )
    assert "BC013" in rules(scan_env.scan())


def test_artifact_retention_default(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - uses: actions/upload-artifact@v4
                with:
                  name: out
                  path: out/
        """
    )
    assert "BC014" in rules(scan_env.scan())


def test_self_hosted_runner(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: [self-hosted, linux]
            timeout-minutes: 10
            steps:
              - run: echo hi
        """
    )
    result = scan_env.scan()
    assert "BC015" in rules(result)
    estimate = result.estimates[0]
    assert estimate.monthly_cost_usd == 0.0


def test_unknown_runner_label(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: mystery-runner
            timeout-minutes: 10
            steps:
              - run: echo hi
        """
    )
    assert "BC016" in rules(scan_env.scan())


def test_pull_request_target_duplication(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: [pull_request, pull_request_target]
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - run: echo hi
        """
    )
    assert "BC017" in rules(scan_env.scan())


def test_needs_cycle(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          a:
            runs-on: ubuntu-latest
            needs: [b]
            timeout-minutes: 10
            steps:
              - run: echo a
          b:
            runs-on: ubuntu-latest
            needs: [a]
            timeout-minutes: 10
            steps:
              - run: echo b
        """
    )
    result = scan_env.scan()
    assert "BC031" in rules(result)
    assert len([f for f in result.findings if f.rule == "BC031"]) == 2


def test_unknown_need(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          a:
            runs-on: ubuntu-latest
            needs: [ghost]
            timeout-minutes: 10
            steps:
              - run: echo a
        """
    )
    assert "BC032" in rules(scan_env.scan())


def test_invalid_cron(scan_env) -> None:
    scan_env.write(
        """
        name: nightly
        on:
          schedule:
            - cron: "99 99 * * *"
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - run: echo hi
        """
    )
    assert "BC033" in rules(scan_env.scan())


def test_empty_scan_reports_info(tmp_path) -> None:
    from baysoz_cicost import Config, run_scan

    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    result = run_scan(workflows, Config())
    assert result.files_scanned == 0
    assert "BC034" in rules(result)
