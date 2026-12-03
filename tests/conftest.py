"""Shared test harness for baysoz-cicost.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import datetime as _dt
import textwrap
from pathlib import Path
from typing import Any

import pytest

from baysoz_cicost import Config, ScanResult, run_scan


class ScanHarness:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.workflows_dir = root / ".github" / "workflows"

    def write(self, text: str, name: str = "ci.yml") -> Path:
        self.workflows_dir.mkdir(parents=True, exist_ok=True)
        path = self.workflows_dir / name
        path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
        return path

    def scan(
        self,
        config: Config | None = None,
        *,
        baseline: dict[str, Any] | None = None,
        today: _dt.date | None = None,
    ) -> ScanResult:
        return run_scan(
            self.workflows_dir,
            config or Config(),
            baseline=baseline,
            today=today,
        )


@pytest.fixture
def scan_env(tmp_path: Path) -> ScanHarness:
    return ScanHarness(tmp_path)


def rules(result: ScanResult) -> set[str]:
    return {finding.rule for finding in result.findings}


def findings_for(result: ScanResult, rule: str) -> list[Any]:
    return [finding for finding in result.findings if finding.rule == rule]
