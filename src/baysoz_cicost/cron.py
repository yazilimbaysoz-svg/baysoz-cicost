"""Deterministic cron frequency estimation for scheduled workflows.

The estimator counts matching minutes across a fixed four-year calendar
(2024-01-01 through 2027-12-31, 1461 days) and divides by 48 months. This
captures leap years and weekday drift without depending on the wall clock.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import datetime as _dt

from .errors import CronError

_WINDOW_START = _dt.date(2024, 1, 1)
_WINDOW_DAYS = 1461
_WINDOW_MONTHS = 48.0

_MONTH_NAMES = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_DOW_NAMES = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}

_ALIASES = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

_FIELDS: tuple[tuple[int, int], ...] = (
    (0, 59),   # minute
    (0, 23),   # hour
    (1, 31),   # day of month
    (1, 12),   # month
    (0, 7),    # day of week (7 == Sunday)
)


def _parse_value(token: str, index: int) -> int:
    token = token.strip().lower()
    if index == 3 and token in _MONTH_NAMES:
        return _MONTH_NAMES[token]
    if index == 4 and token in _DOW_NAMES:
        return _DOW_NAMES[token]
    try:
        return int(token, 10)
    except ValueError as exc:
        raise CronError(f"invalid cron field value {token!r}") from exc


def _expand_field(field: str, index: int) -> set[int]:
    lower, upper = _FIELDS[index]
    values: set[int] = set()
    for part in field.split(","):
        part = part.strip()
        if not part:
            raise CronError("empty cron field component")
        if part in ("*", "?"):
            values.update(range(lower, upper + 1))
            continue
        step = 1
        if "/" in part:
            base, raw_step = part.split("/", 1)
            try:
                step = int(raw_step, 10)
            except ValueError as exc:
                raise CronError(f"invalid cron step {raw_step!r}") from exc
            if step <= 0:
                raise CronError("cron step must be positive")
            part = base
        if part in ("*", "?"):
            start, stop = lower, upper
        elif "-" in part:
            raw_start, raw_stop = part.split("-", 1)
            start = _parse_value(raw_start, index)
            stop = _parse_value(raw_stop, index)
        else:
            start = _parse_value(part, index)
            stop = start
        if start > stop:
            raise CronError(f"cron range start {start} exceeds stop {stop}")
        values.update(range(start, stop + 1, step))
    if not values:
        raise CronError("cron field resolved to no values")
    if index == 4:
        if 7 in values:
            values.discard(7)
            values.add(0)
    for value in values:
        if not lower <= value <= upper:
            raise CronError(f"cron value {value} outside {lower}..{upper}")
    return values


def parse_cron(expression: str) -> tuple[set[int], ...]:
    """Parse a five-field cron expression into resolved value sets."""

    if not isinstance(expression, str):
        raise CronError("cron expression must be a string")
    text = " ".join(expression.strip().split())
    if not text:
        raise CronError("empty cron expression")
    if text.startswith("@"):
        alias = _ALIASES.get(text.lower())
        if alias is None:
            raise CronError(f"unsupported cron alias {text!r}")
        text = alias
    fields = text.split(" ")
    if len(fields) == 6:
        # GitHub does not support seconds; reject rather than silently misread.
        raise CronError("six-field cron expressions are not supported")
    if len(fields) != 5:
        raise CronError("cron expressions must have exactly five fields")
    return tuple(_expand_field(field, index) for index, field in enumerate(fields))


def _day_matches(
    day: _dt.date,
    dom: set[int],
    months: set[int],
    dow: set[int],
    dom_restricted: bool,
    dow_restricted: bool,
) -> bool:
    if day.month not in months:
        return False
    dom_ok = day.day in dom
    cron_dow = (day.weekday() + 1) % 7  # Python Monday=0, cron Sunday=0.
    dow_ok = cron_dow in dow
    if dom_restricted and dow_restricted:
        return dom_ok or dow_ok
    return dom_ok and dow_ok


def monthly_occurrences(expression: str) -> float:
    """Return the average number of firings per calendar month."""

    fields = parse_cron(expression)
    minutes, hours, dom, months, dow = fields
    dom_restricted = dom != set(range(1, 32))
    dow_restricted = dow != set(range(0, 7))
    per_day = len(minutes) * len(hours)
    if per_day == 0:
        return 0.0
    total_days = 0
    current = _WINDOW_START
    for _ in range(_WINDOW_DAYS):
        if _day_matches(current, dom, months, dow, dom_restricted, dow_restricted):
            total_days += 1
        current += _dt.timedelta(days=1)
    return round((total_days * per_day) / _WINDOW_MONTHS, 4)
