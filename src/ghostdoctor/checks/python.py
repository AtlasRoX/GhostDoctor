"""Python Environment health check.

Inspects the Python interpreter that's running GhostDoctor (so the
results are always self-consistent), checks for ``pip``, ``venv`` and
``ensurepip`` availability, and reports the active virtual environment.

All probes use only the Python standard library plus the shared
``utils.process.run_command`` helper -- no duplicated subprocess logic.
Never prints; returns a typed ``PythonReport`` dict.
"""

from __future__ import annotations

import os
import platform
import sys
import sysconfig
from typing import TypedDict

from ghostdoctor.utils.process import CommandResult, run_command

# Sentinel value used for any field whose probe failed.
UNKNOWN: str = "Unknown"

# Below this minor version we emit a yellow "old Python" warning.
_MIN_PYTHON_MINOR: int = 10


# ---------------------------------------------------------------------------
# Typed return value.
# ---------------------------------------------------------------------------


class PythonReport(TypedDict):
    """Typed return value of ``collect_python_info``.

    Every display field is a string; advisory messages live in
    ``warnings``. Keys are identifier-safe; the CLI maps them to
    human labels before rendering.
    """

    python_status: str  # "Available" | "Missing" | "Unknown"
    version: str  # e.g. "3.13.3"
    executable: str  # absolute path to the python binary
    pip_status: str  # "Available" | "Missing" | "Unknown"
    pip_version: str  # e.g. "26.1.1"
    venv_status: str  # "Available" | "Missing" | "Unknown"
    virtual_env: str  # venv name when activated, else "None" / "Unknown"
    site_packages: str  # first user site-packages dir
    architecture: str  # e.g. "aarch64" or "AMD64"
    warnings: list[str]


# ---------------------------------------------------------------------------
# Tiny importability probes.
# ---------------------------------------------------------------------------


def _can_import(module_name: str) -> bool:
    """Return True when ``module_name`` is importable in this interpreter."""
    try:
        __import__(module_name)
        return True
    except Exception:
        return False


def _module_path(module_name: str) -> str | None:
    """Return the on-disk path of an importable module, or None."""
    try:
        module = __import__(module_name)
    except Exception:
        return None
    path: object = getattr(module, "__file__", None)
    return path if isinstance(path, str) else None


# ---------------------------------------------------------------------------
# Virtual environment detection.
# ---------------------------------------------------------------------------


def _is_in_venv() -> bool:
    """True when this interpreter is running inside a virtual environment."""
    # The canonical stdlib check: prefix differs from base_prefix.
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix)


def _virtual_env_name() -> str:
    """Return a short label for the active virtual environment.

    Priority:
      1. ``$VIRTUAL_ENV`` env var -- the path the activating shell set.
      2. The last path segment of ``sys.prefix`` -- works for unactivated
         venvs launched via ``venv/bin/python``.
      3. ``'None'`` when no venv is active.
    """
    if not _is_in_venv():
        return "None"
    env_path: str | None = os.environ.get("VIRTUAL_ENV")
    if env_path:
        # The directory name is the conventional venv name.
        return os.path.basename(env_path.rstrip("/\\")) or UNKNOWN
    prefix: str = sys.prefix.rstrip("/\\")
    return os.path.basename(prefix) or UNKNOWN


# ---------------------------------------------------------------------------
# pip version probe (via utils.process.run_command -- no subprocess duplication).
# ---------------------------------------------------------------------------


def _pip_version_string() -> str:
    """Run ``python -m pip --version`` and return just the version field."""
    result: CommandResult = run_command(
        [sys.executable, "-m", "pip", "--version"],
        timeout=4.0,
    )
    if not result.ok:
        return UNKNOWN
    # Output format: "pip <version> from <location> (python <version>)"
    parts: list[str] = result.stdout.split()
    if len(parts) >= 2 and parts[0].lower() == "pip":
        return parts[1]
    return UNKNOWN


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------


def collect_python_info() -> PythonReport:
    """Collect every Python environment probe and return a ``PythonReport``.

    Inspects the interpreter that's currently running GhostDoctor, so
    the result always reflects the same environment the user is in.
    """
    warnings: list[str] = []

    # Python executable / version.
    executable: str = sys.executable or UNKNOWN
    try:
        version: str = (
            f"{sys.version_info.major}"
            f".{sys.version_info.minor}"
            f".{sys.version_info.micro}"
        )
    except Exception:
        version = UNKNOWN

    # We are running inside Python, so by definition the interpreter is
    # available. The status field exists so the CLI table layout is
    # uniform across all checks.
    python_status = "Available"

    # pip.
    pip_available: bool = _can_import("pip") or _module_path("pip") is not None
    pip_version: str = _pip_version_string() if pip_available else UNKNOWN
    if not pip_available or pip_version == UNKNOWN:
        pip_status = "Missing"
        warnings.append("pip is not available; Python packages cannot be installed.")
    else:
        pip_status = "Available"

    # venv / ensurepip.
    venv_available: bool = _can_import("venv") and _can_import("ensurepip")
    venv_status: str = "Available" if venv_available else "Missing"
    if not venv_available:
        warnings.append("The 'venv' module is not available.")

    # Virtual environment.
    virtual_env: str = _virtual_env_name()

    # Site-packages. ``sysconfig.get_paths()['purelib']`` is the canonical
    # location where third-party (pure-Python) packages are installed and
    # works for both system Pythons and active virtual environments.
    try:
        site_packages: str = sysconfig.get_paths().get("purelib") or UNKNOWN
    except Exception:
        site_packages = UNKNOWN

    # Architecture.
    try:
        architecture: str = platform.machine() or UNKNOWN
    except Exception:
        architecture = UNKNOWN

    # Old Python warning.
    try:
        if sys.version_info.major < 3 or (
            sys.version_info.major == 3 and sys.version_info.minor < _MIN_PYTHON_MINOR
        ):
            warnings.append(
                f"Python {version} is older than 3.{_MIN_PYTHON_MINOR}; consider upgrading."
            )
    except Exception:
        pass

    return PythonReport(
        python_status=python_status,
        version=version,
        executable=executable,
        pip_status=pip_status,
        pip_version=pip_version,
        venv_status=venv_status,
        virtual_env=virtual_env,
        site_packages=site_packages,
        architecture=architecture,
        warnings=warnings,
    )


def python_severity(report: PythonReport) -> str:
    """Return the worst severity implied by ``report``.

    Returns:
      - ``'critical'`` if Python itself is reported missing (rare; would
        mean the running interpreter vanished mid-check).
      - ``'warning'`` for missing pip, missing venv, or old Python.
      - ``'ok'`` otherwise.
    """
    if report["python_status"] == "Missing":
        return "critical"
    if report["pip_status"] == "Missing":
        return "warning"
    if report["venv_status"] == "Missing":
        return "warning"
    for msg in report["warnings"]:
        if "older than" in msg:
            return "warning"
    return "ok"


__all__ = [
    "UNKNOWN",
    "PythonReport",
    "collect_python_info",
    "python_severity",
]  # fmt: skip
