"""Tests for scan aggregation, determinism, waivers and baselines.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import datetime as _dt
import json

import pytest

from baysoz_cicost import Config, to_json
from baysoz_cicost.baseline import BaselineError, compare_baseline, load_baseline
from baysoz_cicost.config import parse_config

from conftest import rules

SIMPLE = """
name: ci
on: push
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - run: echo hi
"""


def test_scan_is_deterministic(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: [push, pull_request]
        jobs:
          build:
            runs-on: ${{ matrix.os }}
            strategy:
              matrix:
                os: [ubuntu-latest, macos-latest, windows-latest]
            steps:
              - uses: actions/checkout@v4
              - run: npm ci
        """
    )
    first = scan_env.scan()
    second = scan_env.scan()
    assert to_json(first) == to_json(second)
    assert first.findings == second.findings


def test_monthly_aggregation_across_workflows(scan_env) -> None:
    scan_env.write(SIMPLE, name="push.yml")
    scan_env.write(
        """
        name: pr
        on: pull_request
        jobs:
          lint:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - run: echo lint
        """,
        name="pr.yml",
    )
    result = scan_env.scan()
    assert result.files_scanned == 2
    assert set(result.monthly_events) == {"push", "pull_request"}
    assert result.monthly_cost_usd == pytest.approx(
        sum(item.monthly_cost_usd for item in result.estimates)
    )
    assert result.monthly_cost_usd > 0


def test_job_cost_breakdown_matches_totals(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          a:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - run: echo a
          b:
            runs-on: windows-latest
            timeout-minutes: 10
            needs: [a]
            steps:
              - run: echo b
        """
    )
    result = scan_env.scan()
    estimate = result.estimates[0]
    job_total = sum(item["cost_usd"] for item in estimate.job_costs.values())
    assert job_total == pytest.approx(estimate.run_cost_usd)
    assert estimate.critical_path_seconds > 0
    assert estimate.parallelism >= 1.0


def test_waiver_suppresses_finding(scan_env) -> None:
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
        """
    )
    config = parse_config(
        '[[waivers]]\nrule = "BC008"\nworkflow = "ci.yml"\n'
        'expires = "2027-01-01"\nreason = "needed"\n'
    )
    result = scan_env.scan(config, today=_dt.date(2026, 6, 1))
    assert "BC008" not in rules(result)
    assert "BC019" not in rules(result)


def test_expired_waiver_reactivates_finding(scan_env) -> None:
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
        """
    )
    config = parse_config(
        '[[waivers]]\nrule = "BC008"\nexpires = "2025-01-01"\nreason = "old"\n'
    )
    result = scan_env.scan(config, today=_dt.date(2026, 6, 1))
    assert "BC008" in rules(result)
    assert "BC019" in rules(result)


def test_unknown_waiver_rule(scan_env) -> None:
    scan_env.write(SIMPLE)
    config = parse_config('[[waivers]]\nrule = "BC999"\n')
    result = scan_env.scan(config)
    assert "BC020" in rules(result)


def test_waiver_by_fingerprint(scan_env) -> None:
    scan_env.write(SIMPLE)
    baseline_config = Config()
    first = scan_env.scan(baseline_config)
    target = next(f for f in first.findings if f.rule == "BC002")
    config = parse_config(
        f'[[waivers]]\nrule = "BC002"\nfingerprint = "{target.fingerprint}"\n'
    )
    result = scan_env.scan(config)
    assert "BC002" not in rules(result)


def test_baseline_regression_detected(scan_env, tmp_path) -> None:
    scan_env.write(SIMPLE)
    baseline = json.loads(to_json(scan_env.scan()))
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
    loaded = load_baseline(baseline_path)

    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - run: echo hi
              - run: docker build -t app .
              - run: docker build -t app2 .
              - run: docker build -t app3 .
        """
    )
    result = scan_env.scan(baseline=loaded)
    assert "BC018" in rules(result)
    assert "BC021" in rules(result)


def test_baseline_absolute_budget(scan_env) -> None:
    scan_env.write(SIMPLE)
    baseline = json.loads(to_json(scan_env.scan()))
    config = parse_config("[budget]\nmax_monthly_usd = 0.0001\n")
    result = scan_env.scan(config, baseline=baseline)
    assert "BC018" in rules(result)


def test_baseline_schema_rejected(tmp_path) -> None:
    path = tmp_path / "bad.json"
    path.write_text('{"schema": "other"}', encoding="utf-8")
    with pytest.raises(BaselineError):
        load_baseline(path)


def test_baseline_invalid_json_rejected(tmp_path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(BaselineError):
        load_baseline(path)


def test_compare_baseline_ignores_tiny_deltas() -> None:
    baseline = {
        "schema": "baysoz-cicost/1",
        "monthly": {"cost_usd": 100.0},
        "workflows": [],
    }
    findings = compare_baseline((), 100.5, baseline, Config())
    assert findings == []


def test_parse_errors_are_isolated(scan_env) -> None:
    scan_env.write(SIMPLE, name="good.yml")
    scan_env.write("name: [broken\n", name="bad.yml")
    result = scan_env.scan()
    assert result.files_scanned == 2
    assert len(result.errors) == 1
    assert any(f.rule == "BC030" for f in result.findings)
    assert result.estimates[0].path == "good.yml"
