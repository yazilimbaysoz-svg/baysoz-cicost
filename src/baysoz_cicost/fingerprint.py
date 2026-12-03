"""Stable, machine-independent finding fingerprints.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import hashlib

_SEPARATOR = "\x1f"


def make_fingerprint(
    rule: str,
    workflow: str,
    job: str | None = None,
    key: str = "",
) -> str:
    """Return a deterministic 16-hex-character fingerprint."""

    payload = _SEPARATOR.join(
        (rule, workflow, job or "", key)
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]
