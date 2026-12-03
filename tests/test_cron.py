"""Tests for deterministic cron frequency estimation.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import pytest

from baysoz_cicost.cron import monthly_occurrences, parse_cron
from baysoz_cicost.errors import CronError


def test_daily_is_one_average_month() -> None:
    assert monthly_occurrences("0 0 * * *") == pytest.approx(30.4375)


def test_hourly_is_24_per_day() -> None:
    assert monthly_occurrences("0 * * * *") == pytest.approx(730.5)


def test_every_four_hours() -> None:
    assert monthly_occurrences("0 */4 * * *") == pytest.approx(182.625)


def test_first_of_month_is_exactly_one() -> None:
    assert monthly_occurrences("0 0 1 * *") == pytest.approx(1.0)


def test_weekly_is_about_four() -> None:
    value = monthly_occurrences("0 0 * * 1")
    assert 4.3 < value < 4.4


def test_sunday_seven_matches_zero() -> None:
    assert monthly_occurrences("0 0 * * 7") == monthly_occurrences("0 0 * * 0")


def test_aliases_are_supported() -> None:
    assert monthly_occurrences("@daily") == pytest.approx(30.4375)
    assert monthly_occurrences("@hourly") == pytest.approx(730.5)


def test_named_months_and_days() -> None:
    fields = parse_cron("0 0 1 jan mon")
    assert 1 in fields[3]
    assert 1 in fields[4]


def test_question_mark_is_star() -> None:
    assert parse_cron("0 0 ? * ?") == parse_cron("0 0 * * *")


def test_six_fields_rejected() -> None:
    with pytest.raises(CronError):
        parse_cron("0 0 0 * * *")


def test_bad_range_rejected() -> None:
    with pytest.raises(CronError):
        parse_cron("60 * * * *")


def test_reversed_range_rejected() -> None:
    with pytest.raises(CronError):
        parse_cron("0 0 20-10 * *")


def test_zero_step_rejected() -> None:
    with pytest.raises(CronError):
        parse_cron("*/0 * * * *")


def test_unknown_alias_rejected() -> None:
    with pytest.raises(CronError):
        parse_cron("@reboot")


def test_empty_rejected() -> None:
    with pytest.raises(CronError):
        parse_cron("   ")
