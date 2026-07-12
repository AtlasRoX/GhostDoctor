"""Storage Health check.

Reports total/used/free disk space and percentage usage, plus whether
Termux's shared-storage permission has been granted. Never prints —
returns a typed dict that the CLI renders.

All probes are wrapped in try/except so a missing path, unreadable
volume, or unsupported platform never crashes the check.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import TypedDict

# Sentinel value used for any field whose probe failed.
UNKNOWN: str = "Unknown"

# Thresholds (percent of FREE space) at which we surface a warning.
# < 5% free  → critical
# < 10% free → warning
_CRITICAL_FREE_PCT: int = 5
_WARNING_FREE_PCT: int = 10

# Canonical Termux paths.
_TERMUX_HOME: str = "/data/data/com.termux/files/home"
_TERMUX_STORAGE: str = "/storage/emulated/0"


# Public type -- lets the CLI render rows uniformly while keeping
# additional, non-display members (e.g. ``warnings``) well typed.
class StorageReport(TypedDict):
    """Typed return value of ``collect_storage_info``.

    Every display field is a string; non-fatal advisories live in the
    ``warnings`` list. Keys are identifier-safe; the CLI maps them to
    human labels before rendering.
    """

    total_space: str
    used: str
    free: str
    usage: str
    free_pct: str
    termux_storage_permission: str
    warnings: list[str]


# ---------------------------------------------------------------------------
# Small probe helpers.
# ---------------------------------------------------------------------------


def _is_termux() -> bool:
    """Return True when we're running inside the Termux app."""
    return (
        os.environ.get("ANDROID_ROOT") is not None
        or Path("/system/bin/getprop").exists()
    )


def _termux_storage_path() -> Path:
    """The directory whose permission state represents Termux shared storage."""
    return Path(_TERMUX_STORAGE)


def _home_dir() -> Path:
    """The most relevant home directory: Termux home if available, else $HOME."""
    termux: Path = Path(_TERMUX_HOME)
    if termux.exists():
        return termux
    return Path.home()


def _safe_disk_usage(path: Path) -> tuple[int, int, int] | None:
    """Run ``shutil.disk_usage`` for ``path`` and return ``(total, used, free)``.

    Returns None when the call fails so callers can substitute the
    ``UNKNOWN`` sentinel for every byte field.
    """
    try:
        usage: object = shutil.disk_usage(str(path))
    except (OSError, ValueError):
        return None
    total = int(getattr(usage, "total", 0))
    used = int(getattr(usage, "used", 0))
    free = int(getattr(usage, "free", 0))
    return total, used, free


def _storage_permission_status() -> str:
    """Detect Termux shared-storage permission state.

    Returns one of three strings the CLI can render verbatim:
      - ``'Granted'``     — the shared-storage path exists and is readable
      - ``'Not Granted'`` — Termux is in use but the path is missing/empty
      - ``'Unknown'``     — we're not in Termux, so the question doesn't apply
    """
    if not _is_termux():
        return UNKNOWN
    target: Path = _termux_storage_path()
    if not target.exists():
        return "Not Granted"
    try:
        # If Termux storage is granted, the folder is browseable; if not,
        # listing it will either fail or return an empty list.
        entries: list[Path] = list(target.iterdir())
        return "Granted" if entries else "Not Granted"
    except (OSError, PermissionError):
        return "Not Granted"


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------


def collect_storage_info() -> StorageReport:
    """Collect every storage probe and return a ``StorageReport``.

    ``Total Space`` / ``Used`` / ``Free`` are byte counts formatted
    via ``utils.files.format_bytes``; ``Usage`` and ``Free_Pct`` come
    from ``utils.files.format_percent``.

    A non-empty ``warnings`` list means disk is dangerously full
    (``storage_severity`` decides whether each warning is yellow/red).
    """
    # Local import keeps this checker import-light and avoids pulling
    # the formatters into modules that don't need them.
    from ghostdoctor.utils.files import format_bytes, format_percent

    disk: tuple[int, int, int] | None = _safe_disk_usage(_home_dir())
    warnings: list[str] = []

    if disk is None:
        # Storage subsystem unreadable -- every byte field is "Unknown",
        # but we still want to report on Termux permission state.
        return StorageReport(
            total_space=UNKNOWN,
            used=UNKNOWN,
            free=UNKNOWN,
            usage=UNKNOWN,
            free_pct=UNKNOWN,
            termux_storage_permission=_storage_permission_status(),
            warnings=warnings,
        )

    total: int
    used: int
    free: int
    total, used, free = disk

    free_pct_value: int = round((free / total) * 100.0) if total > 0 else -1
    free_pct: str = format_percent(free, total)

    if total > 0:
        if free_pct_value < _CRITICAL_FREE_PCT:
            warnings.append(f"Critical: only {free_pct} free disk space.")
        elif free_pct_value < _WARNING_FREE_PCT:
            warnings.append(f"Warning: only {free_pct} free disk space.")

    return StorageReport(
        total_space=format_bytes(total),
        used=format_bytes(used),
        free=format_bytes(free),
        usage=format_percent(used, total),
        free_pct=free_pct,
        termux_storage_permission=_storage_permission_status(),
        warnings=warnings,
    )


def storage_severity(info: StorageReport) -> str:
    """Return the worst status level found in a storage result.

    Returns one of ``'ok'``, ``'warning'``, ``'critical'``, or
    ``'unknown'`` if no severity could be inferred.
    """
    warnings: list[str] = info["warnings"]
    if any(msg.startswith("Critical") for msg in warnings):
        return "critical"
    if any(msg.startswith("Warning") for msg in warnings):
        return "warning"
    if info["total_space"] == UNKNOWN:
        return "unknown"
    return "ok"


__all__ = [
    "UNKNOWN",
    "StorageReport",
    "collect_storage_info",
    "storage_severity",
]  # fmt: skip
