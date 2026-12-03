"""Tests for configuration parsing, pricing and validation.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import datetime as _dt

import pytest

from baysoz_cicost.config import (
    Config,
    parse_config,
)
from baysoz_cicost.errors import ConfigError


def test_default_runner_classes() -> None:
    config = Config()
    assert config.resolve_runner("ubuntu-latest").runner_class == "linux"
    assert config.resolve_runner("windows-latest").runner_class == "windows"
    assert config.resolve_runner("macos-latest").runner_class == "macos"
    assert config.resolve_runner("self-hosted").runner_class == "self-hosted"
    assert config.resolve_runner("totally-custom").runner_class == "unknown"


def test_multipliers_and_prices() -> None:
    config = Config()
    linux = config.resolve_runner("ubuntu-latest")
    windows = config.resolve_runner("windows-latest")
    macos = config.resolve_runner("macos-latest")
    assert windows.usd_per_minute > linux.usd_per_minute
    assert macos.multiplier > windows.multiplier > linux.multiplier
    assert linux.known is True
    assert config.resolve_runner("mystery-box").known is False


def test_self_hosted_is_free_but_recognized() -> None:
    rate = Config().resolve_runner("self-hosted,linux,x64")
    assert rate.runner_class == "self-hosted"
    assert rate.usd_per_minute == 0.0
    assert rate.multiplier == 0.0
    assert rate.known is True


def test_custom_label_price_override() -> None:
    config = parse_config(
        '[runner_prices]\n"ubuntu-latest-8-core" = 0.032\n'
    )
    rate = config.resolve_runner("ubuntu-latest-8-core")
    assert rate.usd_per_minute == 0.032
    assert rate.known is True


def test_class_price_override() -> None:
    config = parse_config("[class_prices]\nlinux = 0.02\n")
    assert config.resolve_runner("ubuntu-latest").usd_per_minute == 0.02


def test_monthly_events_override_and_schedule() -> None:
    config = parse_config(
        "[monthly_events]\npush = 42\nschedule = 7\n"
    )
    assert config.monthly_runs_for("push", 0.0) == 42.0
    assert config.monthly_runs_for("schedule", 30.0) == 7.0
    assert config.monthly_runs_for("unknown-event", 0.0) == 0.0


def test_schedule_defaults_to_cron_count() -> None:
    config = Config()
    assert config.monthly_runs_for("schedule", 12.5) == 12.5


def test_duration_override_precedes_defaults() -> None:
    config = parse_config(
        '[[durations]]\npattern = "npm ci"\nseconds = 5\n'
    )
    assert config.duration_rules()[0].pattern == "npm ci"
    assert config.duration_rules()[0].seconds == 5.0


def test_waiver_parsing_and_expiry() -> None:
    config = parse_config(
        '[[waivers]]\nrule = "BC008"\nworkflow = "ci.yml"\n'
        'job = "build"\nexpires = "2027-01-01"\nreason = "needed"\n'
    )
    waiver = config.waivers[0]
    assert waiver.rule == "BC008"
    assert waiver.expired_on(_dt.date(2026, 12, 31)) is False
    assert waiver.expired_on(_dt.date(2027, 1, 2)) is True


def test_invalid_toml_rejected() -> None:
    with pytest.raises(ConfigError):
        parse_config("this is not toml =")


def test_invalid_budget_type_rejected() -> None:
    with pytest.raises(ConfigError):
        parse_config("[budget]\nmax_monthly_usd = true\n")


def test_negative_budget_rejected() -> None:
    with pytest.raises(ConfigError):
        parse_config("[budget]\nmax_monthly_usd = -1\n")


def test_invalid_matrix_cap_rejected() -> None:
    with pytest.raises(ConfigError):
        parse_config("[budget]\nmax_matrix_combinations = 0\n")


def test_invalid_waiver_expiry_rejected() -> None:
    with pytest.raises(ConfigError):
        parse_config('[[waivers]]\nrule = "BC001"\nexpires = "tomorrow"\n')


def test_duration_missing_pattern_rejected() -> None:
    with pytest.raises(ConfigError):
        parse_config("[[durations]]\nseconds = 5\n")


def test_non_mapping_class_prices_rejected() -> None:
    with pytest.raises(ConfigError):
        parse_config('class_prices = "nope"\n')
