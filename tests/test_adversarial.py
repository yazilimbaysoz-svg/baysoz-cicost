"""Adversarial input tests used by the release tribunal.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import datetime as _dt
import json

from baysoz_cicost import Config, to_json, to_text
from baysoz_cicost.config import parse_config
from baysoz_cicost.parser import expand_matrix

from conftest import rules


def test_matrix_bomb_is_bounded() -> None:
    expansion = expand_matrix(
        {"a": list(range(100)), "b": list(range(100)), "c": list(range(100))}
    )
    assert expansion.opaque is True
    assert expansion.size == 1_000_000
    assert len(expansion.combinations) == 1


def test_scan_reports_matrix_explosion_as_error(scan_env) -> None:
    config = parse_config("[budget]\nmax_matrix_combinations = 4\n")
    scan_env.write(
        """
        name: bomb
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            strategy:
              matrix:
                a: [1, 2, 3, 4]
                b: [1, 2, 3, 4]
            steps:
              - run: echo hi
        """
    )
    result = scan_env.scan(config)
    assert "BC005" in rules(result)
    assert result.severity_counts()["error"] >= 1


def test_deep_yaml_nesting_is_rejected(scan_env) -> None:
    payload = "name: ci\non: push\njobs: " + "[" * 2000 + "]" * 2000 + "\n"
    scan_env.write(payload)
    result = scan_env.scan()
    assert len(result.errors) == 1


def test_non_mapping_jobs_is_rejected(scan_env) -> None:
    scan_env.write("name: ci\non: push\njobs: []\n")
    assert len(scan_env.scan().errors) == 1


def test_non_mapping_job_is_rejected(scan_env) -> None:
    scan_env.write("name: ci\non: push\njobs:\n  build: []\n")
    assert len(scan_env.scan().errors) == 1


def test_non_list_steps_is_rejected(scan_env) -> None:
    scan_env.write(
        "name: ci\non: push\njobs:\n  build:\n    runs-on: ubuntu-latest\n"
        "    steps: {}\n"
    )
    assert len(scan_env.scan().errors) == 1


def test_oversized_workflow_is_rejected(scan_env) -> None:
    scan_env.write("name: ci\non: push\n# " + "x" * 2_000_100 + "\n")
    result = scan_env.scan()
    assert len(result.errors) == 1
    assert "safety limit" in result.errors[0]


def test_unresolved_runner_expression(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ${{ inputs.runner }}
            timeout-minutes: 10
            steps:
              - run: echo hi
        """
    )
    result = scan_env.scan()
    assert "BC016" in rules(result)
    rate_classes = result.workflows[0].jobs["build"].runner_classes
    assert "unknown" in rate_classes


def test_self_needs_cycle(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            needs: [build]
            timeout-minutes: 10
            steps:
              - run: echo hi
        """
    )
    assert "BC031" in rules(scan_env.scan())


def test_non_string_cron_does_not_crash(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on:
          schedule:
            - cron: 12345
        jobs:
          build:
            runs-on: ubuntu-latest
            timeout-minutes: 10
            steps:
              - run: echo hi
        """
    )
    result = scan_env.scan()
    assert result.errors == ()
    assert "BC033" not in rules(result)


def test_duplicate_findings_are_deduplicated(scan_env) -> None:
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
              - uses: actions/checkout@v4
                with:
                  fetch-depth: 0
        """
    )
    result = scan_env.scan()
    assert len([f for f in result.findings if f.rule == "BC008"]) == 1


def test_job_name_is_truncated(scan_env) -> None:
    long_name = "n" * 500
    scan_env.write(
        "name: ci\non: push\njobs:\n  build:\n"
        f"    name: {long_name}\n"
        "    runs-on: ubuntu-latest\n"
        "    timeout-minutes: 10\n"
        "    steps:\n      - run: echo hi\n"
    )
    job = scan_env.scan().workflows[0].jobs["build"]
    assert len(job.name) <= 80


def test_control_characters_in_job_id_are_not_rendered(scan_env) -> None:
    scan_env.write(
        'name: "ci"\non: push\njobs:\n  "build\\u001b[31m":\n'
        "    runs-on: ubuntu-latest\n"
        "    timeout-minutes: 10\n"
        "    steps:\n      - run: echo hi\n"
    )
    result = scan_env.scan()
    assert result.errors == ()
    assert "\x1b" not in to_text(result)


def test_unicode_job_name_is_json_safe(scan_env) -> None:
    scan_env.write(
        'name: "ci-日本語"\non: push\njobs:\n  build:\n'
        '    name: "テスト-🚀"\n'
        "    runs-on: ubuntu-latest\n"
        "    timeout-minutes: 10\n"
        "    steps:\n      - run: echo hi\n"
    )
    result = scan_env.scan()
    data = json.loads(to_json(result))
    assert data["workflows"][0]["name"] == "ci-日本語"
    assert r"\u65e5" in to_json(result)


def test_waiver_with_empty_config_is_safe(scan_env) -> None:
    scan_env.write("name: ci\non: push\njobs: {}\n")
    assert scan_env.scan(Config()).errors == ()


def test_fixed_today_makes_waiver_output_deterministic(scan_env) -> None:
    scan_env.write("name: ci\non: push\njobs: {}\n")
    config = parse_config('[[waivers]]\nrule = "BC008"\nexpires = "2027-01-01"\n')
    first = scan_env.scan(config, today=_dt.date(2026, 1, 1))
    second = scan_env.scan(config, today=_dt.date(2026, 1, 1))
    assert to_json(first) == to_json(second)
