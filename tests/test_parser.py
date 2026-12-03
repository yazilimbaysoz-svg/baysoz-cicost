"""Tests for hardened workflow parsing and matrix expansion.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import os
from pathlib import Path

from baysoz_cicost.config import Config
from baysoz_cicost.parser import (
    discover_workflow_files,
    expand_matrix,
    load_workflow_file,
    normalize_workflow,
)


def test_on_key_is_a_string_not_a_boolean(scan_env) -> None:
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
    workflow = result.workflows[0]
    assert set(workflow.events()) == {"push", "pull_request"}


def test_schedule_cron_is_extracted(scan_env) -> None:
    scan_env.write(
        """
        name: nightly
        on:
          schedule:
            - cron: "0 3 * * *"
            - cron: "0 4 * * 0"
        jobs:
          build:
            runs-on: ubuntu-latest
            steps:
              - run: echo hi
        """
    )
    workflow = scan_env.scan().workflows[0]
    trigger = workflow.trigger_for("schedule")
    assert trigger is not None
    assert trigger.cron == ("0 3 * * *", "0 4 * * 0")


def test_matrix_substitution_resolves_runner(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: ${{ matrix.os }}
            strategy:
              matrix:
                os: [ubuntu-latest, windows-latest]
            steps:
              - run: echo hi
        """
    )
    workflow = scan_env.scan().workflows[0]
    job = workflow.jobs["build"]
    assert job.matrix_size == 2
    assert "linux" in job.runner_classes
    assert "windows" in job.runner_classes


def test_runner_list_self_hosted(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        on: push
        jobs:
          build:
            runs-on: [self-hosted, linux, x64]
            steps:
              - run: echo hi
        """
    )
    job = scan_env.scan().workflows[0].jobs["build"]
    assert "self-hosted" in job.runner_classes


def test_expand_matrix_include_and_exclude() -> None:
    expansion = expand_matrix(
        {
            "os": ["ubuntu-latest", "windows-latest"],
            "node": [20, 22],
            "include": [{"os": "ubuntu-latest", "experimental": True}],
            "exclude": [{"os": "windows-latest", "node": 20}],
        }
    )
    assert expansion.opaque is False
    assert expansion.size == 3
    combos = {tuple(sorted(item.items())) for item in expansion.combinations}
    assert (
        ("experimental", "true"),
        ("node", "20"),
        ("os", "ubuntu-latest"),
    ) in combos


def test_expand_include_only_matrix() -> None:
    expansion = expand_matrix(
        {"include": [{"os": "ubuntu-latest"}, {"os": "windows-latest"}]}
    )
    assert expansion.size == 2
    assert expansion.opaque is False


def test_expand_dynamic_matrix_is_opaque() -> None:
    expansion = expand_matrix({"os": "${{ fromJSON(needs.setup.outputs.matrix) }}"})
    assert expansion.opaque is True
    assert expansion.note is not None


def test_expand_matrix_hard_cap() -> None:
    expansion = expand_matrix({"a": list(range(65)), "b": list(range(65))}, hard_cap=4096)
    assert expansion.opaque is True
    assert expansion.size == 4225


def test_empty_axis_yields_zero_combinations() -> None:
    expansion = expand_matrix({"os": []})
    assert expansion.size == 0
    assert expansion.combinations == ()


def test_duplicate_keys_are_rejected(scan_env) -> None:
    scan_env.write(
        """
        name: ci
        name: shadow
        on: push
        jobs:
          build:
            runs-on: ubuntu-latest
            steps:
              - run: echo hi
        """
    )
    result = scan_env.scan()
    assert len(result.errors) == 1
    assert "duplicate mapping key" in result.errors[0]
    assert any(f.rule == "BC030" for f in result.findings)


def test_invalid_yaml_is_rejected(scan_env) -> None:
    scan_env.write("name: [unclosed\n")
    result = scan_env.scan()
    assert len(result.errors) == 1
    assert any(f.rule == "BC030" for f in result.findings)


def test_missing_jobs_block_is_rejected(scan_env) -> None:
    scan_env.write("name: ci\non: push\n")
    result = scan_env.scan()
    assert len(result.errors) == 1


def test_excessive_aliases_are_rejected(scan_env) -> None:
    scan_env.write('name: "ci"\non: push\njobs: {}\nnote: "' + "*" * 6000 + '"\n')
    result = scan_env.scan()
    assert len(result.errors) == 1
    assert "anchors or aliases" in result.errors[0]


def test_control_characters_are_stripped_from_names(scan_env) -> None:
    scan_env.write(
        'name: "ci\\u001b[31mred"\n'
        "on: push\n"
        "jobs:\n"
        "  build:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - run: echo hi\n"
    )
    workflow = scan_env.scan().workflows[0]
    assert "\x1b" not in workflow.name


def test_symlink_escape_is_skipped(tmp_path: Path) -> None:
    outside = tmp_path / "outside.yml"
    outside.write_text("name: outside\non: push\njobs: {}\n", encoding="utf-8")
    workflows = tmp_path / "repo" / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "inside.yml").write_text(
        "name: inside\non: push\njobs: {}\n", encoding="utf-8"
    )
    os.symlink(outside, workflows / "escape.yml")
    files, base = discover_workflow_files(tmp_path / "repo")
    names = {path.name for path in files}
    assert names == {"inside.yml"}
    assert base == workflows.resolve()


def test_load_single_file_display_path(tmp_path: Path) -> None:
    path = tmp_path / "one.yml"
    path.write_text(
        "name: one\non: push\njobs:\n  b:\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - run: echo ok\n",
        encoding="utf-8",
    )
    workflow = load_workflow_file(path, "one.yml", Config())
    assert workflow.path == "one.yml"
    assert workflow.jobs["b"].name == "b"


def test_normalize_workflow_name_fallback() -> None:
    workflow = normalize_workflow(
        {
            "on": "push",
            "jobs": {
                "b": {
                    "runs-on": "ubuntu-latest",
                    "steps": [{"run": "echo hi"}],
                }
            },
        },
        "fallback-name.yml",
        Config(),
    )
    assert workflow.name == "fallback-name"
