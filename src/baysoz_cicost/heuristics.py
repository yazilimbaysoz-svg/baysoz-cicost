"""Transparent duration heuristics and signal detection.

Every estimate is a modelled default, never a measurement. Rules and
estimates are intentionally conservative and fully overridable from the
``[[durations]]`` configuration table.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from .config import (
    DEFAULT_RUN_LINE_SECONDS,
    DEFAULT_USE_SECONDS,
    Config,
    DurationRule,
)

INSTALL_SIGNALS: tuple[str, ...] = (
    "npm ci",
    "npm install",
    "yarn install",
    "pnpm install",
    "pip install",
    "uv sync",
    "uv pip install",
    "poetry install",
    "bundle install",
    "composer install",
    "cargo build",
    "cargo fetch",
    "go mod download",
    "mvn ",
    "gradle",
    "dotnet restore",
)

OS_MARKERS: tuple[str, ...] = (
    "windows",
    "macos",
    "darwin",
    "brew install",
    "choco ",
    "winget ",
    "xcodebuild",
)


def _first_match(text: str, rules: tuple[DurationRule, ...]) -> float | None:
    lowered = text.lower()
    for rule in rules:
        if rule.pattern.lower() in lowered:
            return rule.seconds
    return None


def _meaningful_lines(script: str) -> list[str]:
    lines: list[str] = []
    for raw in script.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        lines.append(line)
    return lines


def estimate_run_seconds(script: str, config: Config) -> float:
    """Estimate seconds for a ``run`` script using substring heuristics."""

    rules = config.duration_rules()
    total = 0.0
    for line in _meaningful_lines(script):
        total += _first_match(line, rules) or DEFAULT_RUN_LINE_SECONDS
    return min(total, config.budget.max_step_seconds)


def estimate_uses_seconds(uses: str, config: Config) -> float:
    """Estimate seconds for a ``uses`` action invocation."""

    rules = config.duration_rules()
    return min(
        _first_match(uses, rules) or DEFAULT_USE_SECONDS,
        config.budget.max_step_seconds,
    )


def estimate_step_seconds(
    uses: str | None,
    run: str | None,
    config: Config,
) -> float:
    """Estimate one step, applying the configured retry multiplier."""

    if uses:
        seconds = estimate_uses_seconds(uses, config)
    elif run:
        seconds = estimate_run_seconds(run, config)
    else:
        seconds = 0.0
    haystack = f"{uses or ''}\n{run or ''}".lower()
    if "retry" in haystack:
        seconds *= config.budget.retry_multiplier
    return min(seconds, config.budget.max_step_seconds)


def has_install_signal(run: str) -> bool:
    lowered = run.lower()
    return any(signal in lowered for signal in INSTALL_SIGNALS)


def has_cache_signal(uses: str, with_keys: tuple[str, ...]) -> bool:
    lowered = uses.lower()
    if "cache" in lowered:
        return True
    return any("cache" in key.lower() for key in with_keys)


def script_has_retry(run: str) -> bool:
    lowered = run.lower()
    if "retry" in lowered:
        return True
    return "until" in lowered and "sleep" in lowered


def has_os_marker(run: str) -> bool:
    lowered = run.lower()
    return any(marker in lowered for marker in OS_MARKERS)
