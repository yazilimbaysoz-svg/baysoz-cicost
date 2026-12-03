"""Configuration loading, defaults and runner pricing.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import datetime as _dt
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import ConfigError

RUNNER_CLASSES: tuple[str, ...] = ("linux", "windows", "macos", "self-hosted", "unknown")

DEFAULT_CLASS_PRICES: dict[str, float] = {
    "linux": 0.008,
    "windows": 0.016,
    "macos": 0.08,
    "self-hosted": 0.0,
    "unknown": 0.008,
}

DEFAULT_CLASS_MULTIPLIERS: dict[str, float] = {
    "linux": 1.0,
    "windows": 2.0,
    "macos": 10.0,
    "self-hosted": 0.0,
    "unknown": 1.0,
}

DEFAULT_RUNNER_PRICES: dict[str, float] = {
    # Exact-label overrides are intentionally empty by default. Class pricing
    # (linux/windows/macos/self-hosted/unknown) is the source of truth so a
    # [class_prices] override is never shadowed by a built-in exact label.
}

DEFAULT_MONTHLY_EVENTS: dict[str, float] = {
    "push": 100.0,
    "pull_request": 200.0,
    "pull_request_target": 200.0,
    "merge_group": 100.0,
    "workflow_dispatch": 0.0,
    "workflow_call": 0.0,
    "release": 5.0,
}

DEFAULT_DURATIONS: tuple[tuple[str, float], ...] = (
    ("actions/checkout", 20.0),
    ("actions/cache", 15.0),
    ("actions/setup-node", 25.0),
    ("actions/setup-python", 20.0),
    ("actions/setup-go", 20.0),
    ("actions/setup-java", 25.0),
    ("dtolnay/rust-toolchain", 25.0),
    ("swatinem/rust-cache", 15.0),
    ("actions/upload-artifact", 30.0),
    ("actions/download-artifact", 20.0),
    ("docker/setup-buildx-action", 30.0),
    ("docker/build-push-action", 300.0),
    ("docker/build-push", 300.0),
    ("github/codeql-action", 180.0),
    ("actions/github-script", 20.0),
    ("npm ci", 90.0),
    ("npm install", 90.0),
    ("npm test", 120.0),
    ("npm run build", 180.0),
    ("yarn install", 90.0),
    ("pnpm install", 60.0),
    ("pip install", 60.0),
    ("uv sync", 30.0),
    ("uv pip install", 30.0),
    ("poetry install", 90.0),
    ("pytest", 90.0),
    ("tox ", 120.0),
    ("cargo build", 180.0),
    ("cargo test", 180.0),
    ("cargo clippy", 90.0),
    ("go build", 90.0),
    ("go test", 120.0),
    ("go mod download", 30.0),
    ("mvn ", 180.0),
    ("gradle", 240.0),
    ("docker build", 300.0),
    ("make test", 120.0),
    ("make ", 90.0),
    ("terraform init", 45.0),
    ("terraform plan", 60.0),
    ("terraform apply", 120.0),
)

DEFAULT_USE_SECONDS = 40.0
DEFAULT_RUN_LINE_SECONDS = 20.0

_MAX_CONFIG_BYTES = 1_000_000


@dataclass(frozen=True, slots=True)
class Budget:
    max_monthly_usd: float = 250.0
    max_cost_increase_pct: float = 10.0
    max_matrix_combinations: int = 256
    schedule_warn_monthly_usd: float = 25.0
    job_setup_seconds: float = 20.0
    max_step_seconds: float = 3600.0
    retry_multiplier: float = 3.0


@dataclass(frozen=True, slots=True)
class DurationRule:
    pattern: str
    seconds: float


@dataclass(frozen=True, slots=True)
class Waiver:
    rule: str
    workflow: str = "*"
    job: str = "*"
    fingerprint: str = ""
    expires: str = ""
    reason: str = ""

    def expired_on(self, today: _dt.date) -> bool:
        if not self.expires:
            return False
        try:
            expiry = _dt.date.fromisoformat(self.expires)
        except ValueError:
            return True
        return expiry < today


@dataclass(frozen=True, slots=True)
class RunnerRate:
    label: str
    runner_class: str
    usd_per_minute: float
    multiplier: float
    known: bool


@dataclass(frozen=True, slots=True)
class Config:
    budget: Budget = field(default_factory=Budget)
    class_prices: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_CLASS_PRICES)
    )
    class_multipliers: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_CLASS_MULTIPLIERS)
    )
    runner_prices: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_RUNNER_PRICES)
    )
    monthly_events: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_MONTHLY_EVENTS)
    )
    durations: tuple[DurationRule, ...] = ()
    waivers: tuple[Waiver, ...] = ()
    source: str = "<defaults>"

    def classify_runner(self, label: str) -> str:
        text = label.strip().lower()
        if "self-hosted" in text or text == "self_hosted":
            return "self-hosted"
        if "windows" in text:
            return "windows"
        if "macos" in text or "mac-os" in text or "osx" in text:
            return "macos"
        if "ubuntu" in text or "linux" in text:
            return "linux"
        return "unknown"

    def resolve_runner(self, label: str) -> RunnerRate:
        normalized = label.strip().lower()
        runner_class = self.classify_runner(normalized)
        exact = self.runner_prices.get(normalized)
        if exact is not None:
            price = exact
            known = True
        else:
            price = self.class_prices.get(runner_class, DEFAULT_CLASS_PRICES["unknown"])
            known = runner_class != "unknown"
        multiplier = self.class_multipliers.get(
            runner_class, DEFAULT_CLASS_MULTIPLIERS["unknown"]
        )
        return RunnerRate(
            label=label,
            runner_class=runner_class,
            usd_per_minute=float(price),
            multiplier=float(multiplier),
            known=known,
        )

    def monthly_runs_for(self, event: str, cron_runs: float) -> float:
        if event == "schedule":
            return float(self.monthly_events.get("schedule", cron_runs))
        return float(self.monthly_events.get(event, 0.0))

    def duration_rules(self) -> tuple[DurationRule, ...]:
        custom = self.durations
        fallback = tuple(
            DurationRule(pattern=pattern, seconds=seconds)
            for pattern, seconds in DEFAULT_DURATIONS
        )
        return custom + fallback


def _require_mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{where} must be a table")
    return value


def _as_float(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{where} must be a number")
    number = float(value)
    if number < 0:
        raise ConfigError(f"{where} must be non-negative")
    return number


def _as_positive_float(value: Any, where: str) -> float:
    number = _as_float(value, where)
    if number <= 0:
        raise ConfigError(f"{where} must be positive")
    return number


def _as_int(value: Any, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{where} must be an integer")
    if value < 1:
        raise ConfigError(f"{where} must be at least 1")
    return value


def _string_list(value: Any, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{where} must be a list of strings")
    return list(value)


def _load_budget(raw: Any) -> Budget:
    data = _require_mapping(raw or {}, "[budget]")
    defaults = Budget()
    return Budget(
        max_monthly_usd=_as_float(
            data.get("max_monthly_usd", defaults.max_monthly_usd),
            "budget.max_monthly_usd",
        ),
        max_cost_increase_pct=_as_float(
            data.get("max_cost_increase_pct", defaults.max_cost_increase_pct),
            "budget.max_cost_increase_pct",
        ),
        max_matrix_combinations=_as_int(
            data.get("max_matrix_combinations", defaults.max_matrix_combinations),
            "budget.max_matrix_combinations",
        ),
        schedule_warn_monthly_usd=_as_float(
            data.get("schedule_warn_monthly_usd", defaults.schedule_warn_monthly_usd),
            "budget.schedule_warn_monthly_usd",
        ),
        job_setup_seconds=_as_float(
            data.get("job_setup_seconds", defaults.job_setup_seconds),
            "budget.job_setup_seconds",
        ),
        max_step_seconds=_as_positive_float(
            data.get("max_step_seconds", defaults.max_step_seconds),
            "budget.max_step_seconds",
        ),
        retry_multiplier=_as_positive_float(
            data.get("retry_multiplier", defaults.retry_multiplier),
            "budget.retry_multiplier",
        ),
    )


def _load_price_table(raw: Any, where: str) -> dict[str, float]:
    if raw is None:
        return {}
    data = _require_mapping(raw, where)
    table: dict[str, float] = {}
    for key, value in data.items():
        if not isinstance(key, str) or not key.strip():
            raise ConfigError(f"{where} keys must be non-empty strings")
        table[key.strip().lower()] = _as_float(value, f"{where}.{key}")
    return table


def _load_events(raw: Any) -> dict[str, float]:
    data = _require_mapping(raw or {}, "[monthly_events]")
    events = dict(DEFAULT_MONTHLY_EVENTS)
    for key, value in data.items():
        if not isinstance(key, str):
            raise ConfigError("monthly_events keys must be strings")
        events[key] = _as_float(value, f"monthly_events.{key}")
    return events


def _load_durations(raw: Any) -> tuple[DurationRule, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ConfigError("[[durations]] must be an array of tables")
    rules: list[DurationRule] = []
    for index, entry in enumerate(raw):
        data = _require_mapping(entry, f"durations[{index}]")
        pattern = data.get("pattern")
        if not isinstance(pattern, str) or not pattern.strip():
            raise ConfigError(f"durations[{index}].pattern must be a string")
        seconds = _as_positive_float(
            data.get("seconds"), f"durations[{index}].seconds"
        )
        rules.append(DurationRule(pattern=pattern.strip(), seconds=seconds))
    return tuple(rules)


def _load_waivers(raw: Any) -> tuple[Waiver, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ConfigError("[[waivers]] must be an array of tables")
    waivers: list[Waiver] = []
    for index, entry in enumerate(raw):
        data = _require_mapping(entry, f"waivers[{index}]")
        rule = data.get("rule")
        if not isinstance(rule, str) or not rule.strip():
            raise ConfigError(f"waivers[{index}].rule must be a string")
        workflow = data.get("workflow", "*")
        job = data.get("job", "*")
        fingerprint = data.get("fingerprint", "")
        expires = data.get("expires", "")
        reason = data.get("reason", "")
        for value, name in (
            (workflow, "workflow"),
            (job, "job"),
            (fingerprint, "fingerprint"),
            (expires, "expires"),
            (reason, "reason"),
        ):
            if not isinstance(value, str):
                raise ConfigError(f"waivers[{index}].{name} must be a string")
        if expires:
            try:
                _dt.date.fromisoformat(expires)
            except ValueError as exc:
                raise ConfigError(
                    f"waivers[{index}].expires must be an ISO date (YYYY-MM-DD)"
                ) from exc
        waivers.append(
            Waiver(
                rule=rule.strip(),
                workflow=workflow,
                job=job,
                fingerprint=fingerprint,
                expires=expires,
                reason=reason,
            )
        )
    return tuple(waivers)


def parse_config(text: str, source: str = "<memory>") -> Config:
    """Parse a TOML configuration document."""

    if len(text.encode("utf-8")) > _MAX_CONFIG_BYTES:
        raise ConfigError("configuration file exceeds the 1 MB safety limit")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML: {exc}") from exc
    data = _require_mapping(data, "configuration")
    budget = _load_budget(data.get("budget"))
    class_prices = dict(DEFAULT_CLASS_PRICES)
    class_prices.update(_load_price_table(data.get("class_prices"), "[class_prices]"))
    multipliers = dict(DEFAULT_CLASS_MULTIPLIERS)
    multipliers.update(
        _load_price_table(
            data.get("class_multipliers"), "[class_multipliers]"
        )
    )
    runner_prices = dict(DEFAULT_RUNNER_PRICES)
    runner_prices.update(
        _load_price_table(data.get("runner_prices"), "[runner_prices]")
    )
    return Config(
        budget=budget,
        class_prices=class_prices,
        class_multipliers=multipliers,
        runner_prices=runner_prices,
        monthly_events=_load_events(data.get("monthly_events")),
        durations=_load_durations(data.get("durations")),
        waivers=_load_waivers(data.get("waivers")),
        source=source,
    )


def load_config(path: Path | None) -> Config:
    """Load a config file from disk, or return defaults."""

    if path is None:
        return Config()
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ConfigError(f"cannot read configuration {path}: {exc}") from exc
    if len(raw) > _MAX_CONFIG_BYTES:
        raise ConfigError("configuration file exceeds the 1 MB safety limit")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ConfigError(f"configuration {path} is not valid UTF-8") from exc
    return parse_config(text, source=str(path))
