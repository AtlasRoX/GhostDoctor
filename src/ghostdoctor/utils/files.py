"""File-size and number-formatting helpers.

Pure formatting utilities — no I/O, no platform calls, no Rich. Used by
storage (and later network/uptime) checkers to render byte counts the
same way across the CLI.
"""

from __future__ import annotations

from typing import Final

# Binary-prefix units (powers of 1024). Final module-level constants — no globals.
_UNIT_BYTES: Final[str] = "B"
_UNIT_KIB: Final[str] = "KB"
_UNIT_MIB: Final[str] = "MB"
_UNIT_GIB: Final[str] = "GB"
_UNIT_TIB: Final[str] = "TB"
_UNIT_PIB: Final[str] = "PB"

# 1 KiB, 1 MiB, ... in bytes
_KIB: Final[int] = 1024**1
_MIB: Final[int] = 1024**2
_GIB: Final[int] = 1024**3
_TIB: Final[int] = 1024**4
_PIB: Final[int] = 1024**5


def _pick_unit(num_bytes: int) -> tuple[float, str]:
    """Return a (scaled_value, unit_label) pair for human display."""
    value: float = float(num_bytes)
    if abs(value) < _KIB:
        return value, _UNIT_BYTES
    if abs(value) < _MIB:
        return value / _KIB, _UNIT_KIB
    if abs(value) < _GIB:
        return value / _MIB, _UNIT_MIB
    if abs(value) < _TIB:
        return value / _GIB, _UNIT_GIB
    if abs(value) < _PIB:
        return value / _TIB, _UNIT_TIB
    return value / _PIB, _UNIT_PIB


def format_bytes(num_bytes: int) -> str:
    """Format a byte count as a short human string like ``'12.0 MB'``.

    Falls back to ``'Unknown'`` for negative or otherwise unusable input.
    """
    if not isinstance(num_bytes, (int, float)) or num_bytes < 0:
        return "Unknown"
    scaled, unit = _pick_unit(int(num_bytes))
    if unit == _UNIT_BYTES:
        return f"{int(scaled)} B"
    return f"{scaled:.1f} {unit}"


def format_percent(numerator: int, denominator: int) -> str:
    """Format a ratio as a percentage string like ``'32%'``.

    Returns ``'Unknown'`` when the denominator is zero/invalid.
    """
    try:
        denom = float(denominator)
        num = float(numerator)
    except (TypeError, ValueError):
        return "Unknown"
    if denom <= 0:
        return "Unknown"
    pct: float = (num / denom) * 100.0
    return f"{round(pct)}%"


__all__ = ["format_bytes", "format_percent"]
