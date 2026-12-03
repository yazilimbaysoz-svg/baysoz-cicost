"""Tests for CLI behaviour, exit codes and attribution.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from baysoz_cicost.cli import main

WARNING_WORKFLOW = """
name: ci
on: [push, pull_request]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
"""


def _repo(tmp_path: Path, text: str = WARNING_WORKFLOW) -> Path:
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "ci.yml").write_text(text, encoding="utf-8")
    return tmp_path


def test_version_attributes_baysoz_labs(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    output = capsys.readouterr().out
    assert "baysoz-cicost 1.0.0" in output
    assert "Baysöz Labs" in output
    assert "baysozlabs@proton.me" in output


def test_help_attributes_baysoz_labs(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    output = capsys.readouterr().out
    assert "Baysöz Labs <baysozlabs@proton.me>" in output
    assert "--fail-on" in output


def test_list_rules(capsys) -> None:
    assert main(["--list-rules"]) == 0
    output = capsys.readouterr().out
    assert "BC001" in output
    assert "Baysöz Labs" in output


def test_explain_known_rule(capsys) -> None:
    assert main(["--explain", "BC007"]) == 0
    output = capsys.readouterr().out
    assert "Missing dependency cache" in output
    assert "baysozlabs@proton.me" in output


def test_explain_unknown_rule(capsys) -> None:
    assert main(["--explain", "BC999"]) == 2
    assert "unknown rule" in capsys.readouterr().err


def test_default_gate_fails_on_warning(tmp_path, capsys) -> None:
    repo = _repo(tmp_path)
    assert main([str(repo)]) == 1
    assert "BC001" in capsys.readouterr().out


def test_fail_on_error_passes_info_and_warning(tmp_path, capsys) -> None:
    repo = _repo(tmp_path)
    assert main([str(repo), "--fail-on", "error"]) == 0
    assert "BC001" in capsys.readouterr().out


def test_fail_on_none_passes(tmp_path) -> None:
    repo = _repo(tmp_path)
    assert main([str(repo), "--fail-on", "none"]) == 0


def test_parse_error_fails(tmp_path, capsys) -> None:
    repo = _repo(tmp_path, "name: [broken\n")
    assert main([str(repo), "--fail-on", "error"]) == 1
    assert "BC030" in capsys.readouterr().out


def test_missing_path_is_usage_error(tmp_path, capsys) -> None:
    assert main([str(tmp_path / "nope")]) == 2
    assert "baysoz-cicost:" in capsys.readouterr().err


def test_output_file(tmp_path, capsys) -> None:
    repo = _repo(tmp_path)
    destination = tmp_path / "report.json"
    code = main(
        [
            str(repo),
            "--format",
            "json",
            "--output",
            str(destination),
            "--fail-on",
            "none",
        ]
    )
    assert code == 0
    assert capsys.readouterr().out == ""
    data = json.loads(destination.read_text(encoding="utf-8"))
    assert data["schema"] == "baysoz-cicost/1"


def test_quiet_suppresses_stdout(tmp_path, capsys) -> None:
    repo = _repo(tmp_path)
    assert main([str(repo), "--quiet", "--fail-on", "none"]) == 0
    assert capsys.readouterr().out == ""


def test_invalid_today_is_usage_error(tmp_path, capsys) -> None:
    repo = _repo(tmp_path)
    assert main([str(repo), "--today", "not-a-date"]) == 2
    assert "--today" in capsys.readouterr().err


def test_negative_budget_is_usage_error(tmp_path, capsys) -> None:
    repo = _repo(tmp_path)
    assert main([str(repo), "--max-monthly-usd", "-1"]) == 2
    assert "non-negative" in capsys.readouterr().err


def test_missing_config_is_usage_error(tmp_path, capsys) -> None:
    repo = _repo(tmp_path)
    assert main([str(repo), "--config", str(tmp_path / "nope.toml")]) == 2
    assert "cannot read configuration" in capsys.readouterr().err


def test_config_and_budget_override(tmp_path, capsys) -> None:
    repo = _repo(tmp_path)
    config = tmp_path / "cicost.toml"
    config.write_text(
        "[budget]\nmax_monthly_usd = 0.0001\n", encoding="utf-8"
    )
    baseline = tmp_path / "baseline.json"
    baseline.write_text(
        json.dumps(
            {
                "schema": "baysoz-cicost/1",
                "monthly": {"cost_usd": 0.5},
                "workflows": [],
            }
        ),
        encoding="utf-8",
    )
    code = main(
        [
            str(repo),
            "--config",
            str(config),
            "--baseline",
            str(baseline),
            "--fail-on",
            "error",
        ]
    )
    assert code == 1
    assert "BC018" in capsys.readouterr().out


def test_sarif_output_is_valid_json(tmp_path) -> None:
    repo = _repo(tmp_path)
    destination = tmp_path / "report.sarif"
    code = main(
        [
            str(repo),
            "--format",
            "sarif",
            "--output",
            str(destination),
            "--fail-on",
            "none",
        ]
    )
    assert code == 0
    data = json.loads(destination.read_text(encoding="utf-8"))
    assert data["version"] == "2.1.0"
