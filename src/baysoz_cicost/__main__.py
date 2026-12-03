"""Module entry point: ``python -m baysoz_cicost``.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
