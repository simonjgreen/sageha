"""Decode Sage/Breville cloud error lists without inferring tank level."""

from __future__ import annotations

import logging
from typing import Any

_LOGGER = logging.getLogger(__name__)

# LowWaterLevel and WaterTankEmpty (also reported for a missing tank).
LOW_WATER_ERROR_CODES = frozenset({31102, 29120})


def decode_errors(errors: Any) -> tuple[bool | None, list[int]]:
    """Return the water indication and all valid codes, even in mixed reports."""
    if not isinstance(errors, list):
        return None, []

    codes = []
    malformed = False
    for error in errors:
        code = error.get("code") if isinstance(error, dict) else None
        if isinstance(code, str) and code.isascii() and code.isdecimal():
            try:
                code = int(code)
            except ValueError:  # Exceeds Python's integer string conversion limit.
                malformed = True
                continue
        if type(code) is not int:
            malformed = True
            continue
        codes.append(code)
        if code not in LOW_WATER_ERROR_CODES:
            _LOGGER.debug("Unrecognized appliance error code: %s", code)

    if LOW_WATER_ERROR_CODES.intersection(codes):
        return True, codes
    return (None if malformed else False), codes
