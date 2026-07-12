"""System Information health check.

Collects basic host metadata (OS, kernel, architecture, Python version,
current user, hostname, cwd, current time, and best-effort uptime) using
only the Python standard library. Designed to be safe on every supported
platform (Termux, Linux, macOS, Windows) — every probe is wrapped in a
try/except and falls back to "Unknown" so the checker never crashes.

The checker returns a plain dictionary and does NOT print anything.
Rendering is the responsibility of the calling command.
"""

from __future__ import annotations

import getpass
import os
import platform
import socket
import sys
from datetime import datetime
from pathlib import Path

from ghostdoctor.utils.process import run_command

# Sentinel value used for every field whose probe failed.
UNKNOWN: str = "Unknown"

# Optional dependency-free termux-detect. ANDROID_ROOT is set inside Termux.
_TERMUX_ENV_VAR: str = "ANDROID_ROOT"

# Short timeout for the shell probes (uname, getprop). These are local
# queries and should never need more than a second.
_SHELL_TIMEOUT_S: float = 1.0


# ---------------------------------------------------------------------------
# Individual probes — each one is small, typed, and returns a string.
# ---------------------------------------------------------------------------


def _read_text_file(path: Path) -> str | None:
    """Return the first line of `path` stripped, or None on any failure."""
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return handle.readline().strip() or None
    except OSError:
        return None


def _run_shell(command: str, *args: str) -> str | None:
    """Run a short external command via ``utils.process.run_command``.

    Returns the trimmed stdout when the command succeeds, ``None`` on
    any failure (missing binary, timeout, non-zero exit).
    """
    result = run_command([command, *args], timeout=_SHELL_TIMEOUT_S)
    if not result.ok or not result.stdout:
        return None
    return result.stdout


def _get_os() -> str:
    """Human-readable operating system name (e.g. 'Linux', 'Darwin', 'Windows')."""
    try:
        value: str = platform.system() or UNKNOWN
    except Exception:
        return UNKNOWN
    return value


def _is_termux() -> bool:
    """Return True if we are running inside Termux."""
    if os.environ.get(_TERMUX_ENV_VAR):
        return True
    return Path("/system/bin/getprop").exists()


def _get_android_version() -> str:
    """Android version via `getprop ro.build.version.release` (Termux only)."""
    if not _is_termux():
        return UNKNOWN
    value: str | None = _run_shell("getprop", "ro.build.version.release")
    return value if value else UNKNOWN


def _get_kernel_version() -> str:
    """Linux kernel version from /proc/version, falling back to platform.release()."""
    proc_version: str | None = _read_text_file(Path("/proc/version"))
    if proc_version is not None:
        return proc_version
    try:
        return platform.release() or UNKNOWN
    except Exception:
        return UNKNOWN


def _get_architecture() -> str:
    """CPU architecture (e.g. 'aarch64', 'x86_64')."""
    try:
        return platform.machine() or UNKNOWN
    except Exception:
        return UNKNOWN


def _get_machine_type() -> str:
    """Detailed machine/SoC description (e.g. 'A14 Bionic').

    Best-effort: relies on `uname -m` where available, otherwise platform.processor().
    """
    uname_m: str | None = _run_shell("uname", "-m")
    if uname_m:
        return uname_m
    try:
        return platform.processor() or UNKNOWN
    except Exception:
        return UNKNOWN


def _get_python_version() -> str:
    """Python interpreter version (e.g. '3.13.2')."""
    try:
        return f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    except Exception:
        return UNKNOWN


def _get_current_user() -> str:
    """Name of the current user."""
    try:
        return getpass.getuser() or UNKNOWN
    except Exception:
        try:
            login: str | None = os.getlogin()
            return login if login else UNKNOWN
        except Exception:
            return UNKNOWN


def _get_hostname() -> str:
    """Hostname of the machine."""
    try:
        return socket.gethostname() or UNKNOWN
    except Exception:
        try:
            return platform.node() or UNKNOWN
        except Exception:
            return UNKNOWN


def _get_cwd() -> str:
    """Current working directory."""
    try:
        return str(Path.cwd())
    except Exception:
        return UNKNOWN


def _get_current_time() -> str:
    """Local timestamp formatted as YYYY-MM-DD HH:MM:SS."""
    try:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return UNKNOWN


def _get_uptime() -> str:
    """Best-effort system uptime in seconds (Linux: /proc/uptime; else 'Unknown')."""
    raw: str | None = _read_text_file(Path("/proc/uptime"))
    if raw is None:
        return UNKNOWN
    try:
        seconds_str: str = raw.split()[0]
        seconds: float = float(seconds_str)
        return f"{int(seconds)}s"
    except (ValueError, IndexError):
        return UNKNOWN


# ---------------------------------------------------------------------------
# Public API — single entry point that the CLI calls.
# ---------------------------------------------------------------------------


def collect_system_info() -> dict[str, str]:
    """Collect every system probe and return them as a flat dictionary.

    The keys are stable display labels used by the CLI; the values are
    always strings (never raise). On any failure a probe returns "Unknown".
    """
    return {
        "Operating System": _get_os(),
        "Android Version": _get_android_version(),
        "Kernel": _get_kernel_version(),
        "Architecture": _get_architecture(),
        "Machine Type": _get_machine_type(),
        "Python": _get_python_version(),
        "User": _get_current_user(),
        "Hostname": _get_hostname(),
        "Working Directory": _get_cwd(),
        "Current Time": _get_current_time(),
        "Uptime": _get_uptime(),
    }


__all__ = ["UNKNOWN", "collect_system_info"]
