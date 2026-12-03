"""Exception hierarchy for baysoz-cicost.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations


class CicostError(Exception):
    """Base class for all expected baysoz-cicost failures."""


class ConfigError(CicostError):
    """A configuration file is missing fields or contains invalid values."""


class ParseError(CicostError):
    """A workflow file cannot be safely normalized."""


class CronError(CicostError):
    """A cron expression is invalid or unsupported."""
