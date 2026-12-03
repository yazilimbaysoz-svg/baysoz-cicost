"""Tests for text, JSON, SARIF and Markdown renderers.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json

from baysoz_cicost.report import render

WORKFLOW = """
name: ci
on: [push, pull_request]
jobs:
  build:
    runs-on: ${{ matrix.os }}
    strategy:
      matrix:
        os: [ubuntu-latest, macos-latest]
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - run: npm ci
"""


def test_text_renderer_has_attribution(scan_env) -> None:
    scan_env.write(WORKFLOW)
    text = render(scan_env.scan(), "text")
    assert "Baysöz Labs <baysozlabs@proton.me>" in text
    assert "MONTHLY ESTIMATE" in text
    assert "FINDINGS" in text
    assert "BC001" in text


def test_json_renderer_contract(scan_env) -> None:
    scan_env.write(WORKFLOW)
    data = json.loads(render(scan_env.scan(), "json"))
    assert data["schema"] == "baysoz-cicost/1"
    assert data["tool"]["vendor"] == "Baysöz Labs"
    assert data["tool"]["contact"] == "baysozlabs@proton.me"
    assert isinstance(data["findings"], list)
    assert data["monthly"]["cost_usd"] >= 0
    assert "workflow_runs_by_event" in data["monthly"]


def test_sarif_renderer_contract(scan_env) -> None:
    scan_env.write(WORKFLOW)
    sarif = json.loads(render(scan_env.scan(), "sarif"))
    assert sarif["version"] == "2.1.0"
    run = sarif["runs"][0]
    driver = run["tool"]["driver"]
    assert driver["name"] == "baysoz-cicost"
    assert driver["organization"] == "Baysöz Labs"
    assert "baysozlabs@proton.me" in driver["fullName"] or "Baysöz" in driver["fullName"]
    assert run["properties"]["attribution"] == "Baysöz Labs <baysozlabs@proton.me>"
    assert driver["rules"]
    assert run["results"]
    for result in run["results"]:
        assert result["level"] in {"error", "warning", "note"}
        assert result["partialFingerprints"]["baysozCicost/v1"]
        assert result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]


def test_markdown_renderer(scan_env) -> None:
    scan_env.write(WORKFLOW)
    markdown = render(scan_env.scan(), "markdown")
    assert markdown.startswith("# baysoz-cicost report")
    assert "Baysöz Labs" in markdown
    assert "| Workflow |" in markdown
    assert "Fingerprint" in markdown


def test_unknown_format_rejected(scan_env) -> None:
    scan_env.write(WORKFLOW)
    result = scan_env.scan()
    try:
        render(result, "xml")
    except ValueError as exc:
        assert "unknown format" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_control_characters_not_rendered(scan_env) -> None:
    scan_env.write(WORKFLOW, name="ci\x1b[31m.yml")
    text = render(scan_env.scan(), "text")
    assert "\x1b" not in text
