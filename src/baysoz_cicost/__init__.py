"""baysoz-cicost — deterministic GitHub Actions CI cost and waste auditor.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT

Public API::

    from baysoz_cicost import Config, run_scan
    from pathlib import Path

    result = run_scan(Path(".github/workflows"), Config())
    print(result.monthly_cost_usd)
"""

from __future__ import annotations

from .analysis import run_scan
from .config import Budget, Config, load_config, parse_config
from .errors import CicostError, ConfigError, CronError, ParseError
from .model import Finding, ScanResult, Workflow, WorkflowEstimate
from .report import render, to_json, to_markdown, to_sarif, to_text
from .version import ATTRIBUTION, EMAIL, HOMEPAGE, VENDOR, __version__

__all__ = [
    "ATTRIBUTION",
    "Budget",
    "CicostError",
    "Config",
    "ConfigError",
    "CronError",
    "EMAIL",
    "Finding",
    "HOMEPAGE",
    "ParseError",
    "ScanResult",
    "VENDOR",
    "Workflow",
    "WorkflowEstimate",
    "__version__",
    "load_config",
    "parse_config",
    "render",
    "run_scan",
    "to_json",
    "to_markdown",
    "to_sarif",
    "to_text",
]
