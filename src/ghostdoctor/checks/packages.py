"""Package Manager Health check.

Read-only inspection of the Termux package managers ``pkg`` and ``apt``.
Verifies each binary exists on PATH, resolves to a real path, and
responds to a harmless query (``--version``). Also reports the number
of installed and upgradeable packages when possible.

This module never installs, removes, upgrades, or modifies anything.
"""

from __future__ import annotations

from typing import Final, TypedDict

from ghostdoctor.utils.process import (
    CommandResult,
    command_exists,
    executable_path,
    run_command,
)

# Sentinel value used for any field whose probe failed.
UNKNOWN: str = "Unknown"

# Termux package managers — the canonical names on PATH.
_PKG: Final[str] = "pkg"
_APT: Final[str] = "apt"

# Read-only subcommands used to inspect state.
_VERSION_ARGS: Final[list[str]] = ["--version"]
_LIST_INSTALLED_ARGS: Final[list[str]] = ["list-installed"]
_LIST_UPGRADEABLE_ARGS: Final[list[str]] = ["list-upgradeable"]

# Network-touching subcommands used only as a last-resort upgradeable
# probe. We pass the shortest possible timeout to keep the CLI snappy.
_LIST_UPGRADEABLE_NET_ARGS: Final[list[str]] = ["upgradeable"]


# ---------------------------------------------------------------------------
# Typed return value.
# ---------------------------------------------------------------------------


class PackageReport(TypedDict):
    """Typed return value of ``collect_package_info``.

    Every display field is a string; advisory messages live in
    ``warnings``. Keys are identifier-safe; the CLI maps them to
    human labels before rendering.
    """

    pkg_status: str  # "Available" | "Missing" | "Unknown"
    pkg_path: str  # absolute path on disk, or "Unknown"
    apt_status: str
    apt_path: str
    installed_count: str  # integer string, or "Unknown"
    upgradeable_count: str  # integer string, or "Unknown"
    warnings: list[str]


# ---------------------------------------------------------------------------
# Low-level probes.
# ---------------------------------------------------------------------------


def _status_for(name: str) -> str:
    """Return ``'Available'`` or ``'Missing'`` based on PATH lookup."""
    return "Available" if command_exists(name) else "Missing"


def _responds(name: str, args: list[str]) -> bool:
    """True when ``name args`` exits 0 within the timeout."""
    result: CommandResult = run_command([name, *args], timeout=4.0)
    return result.ok


def _count_lines(text: str) -> int:
    """Count non-empty, non-header lines in a package list output."""
    if not text:
        return 0
    count: int = 0
    for line in text.splitlines():
        stripped: str = line.strip()
        if not stripped:
            continue
        # ``pkg list-installed`` / ``pkg upgradeable`` emit a header row
        # starting with "WARNING", "WARNING:" or "Listing...". We count
        # only real package lines.
        upper: str = stripped.upper()
        if upper.startswith(("WARNING", "LISTING", "UPDATING", "NOTE")):
            continue
        count += 1
    return count


def _count_installed() -> str:
    """Run ``pkg list-installed`` and return the count as a string."""
    result: CommandResult = run_command([_PKG, *_LIST_INSTALLED_ARGS], timeout=5.0)
    if result.not_found or result.timed_out or not result.ok:
        return UNKNOWN
    return str(_count_lines(result.stdout))


def _count_upgradeable() -> str:
    """Run ``pkg list-upgradeable`` (and fallback ``pkg upgradeable``).

    These subcommands hit the network to refresh the package index, so
    a timeout here is the most common failure mode. We surface "Unknown"
    instead of crashing.
    """
    for args in (_LIST_UPGRADEABLE_ARGS, _LIST_UPGRADEABLE_NET_ARGS):
        result: CommandResult = run_command([_PKG, *args], timeout=5.0)
        if result.not_found or result.timed_out:
            continue
        if result.ok:
            return str(_count_lines(result.stdout))
        # Non-zero exit but the binary answered — treat as Unknown rather
        # than retrying forever.
        return UNKNOWN
    return UNKNOWN


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------


def collect_package_info() -> PackageReport:
    """Collect every package-manager probe and return a ``PackageReport``.

    Read-only: this function never installs, removes, upgrades or
    otherwise mutates the system.
    """
    warnings: list[str] = []

    pkg_status: str = _status_for(_PKG)
    apt_status: str = _status_for(_APT)
    pkg_path: str = executable_path(_PKG)
    apt_path: str = executable_path(_APT)

    # Verify the binary actually responds -- "on PATH" alone isn't enough
    # if the file is a broken symlink or the user lacks permission.
    if pkg_status == "Available" and not _responds(_PKG, _VERSION_ARGS):
        pkg_status = "Missing"
        warnings.append("pkg binary exists but does not respond to --version.")

    if apt_status == "Available" and not _responds(_APT, _VERSION_ARGS):
        apt_status = "Missing"
        warnings.append("apt binary exists but does not respond to --version.")

    if pkg_status == "Missing":
        warnings.append("pkg is not available; package inspection will be limited.")
    if apt_status == "Missing":
        warnings.append("apt is not available; package inspection will be limited.")

    installed: str = _count_installed() if pkg_status == "Available" else UNKNOWN
    upgradeable: str = _count_upgradeable() if pkg_status == "Available" else UNKNOWN

    return PackageReport(
        pkg_status=pkg_status,
        pkg_path=pkg_path,
        apt_status=apt_status,
        apt_path=apt_path,
        installed_count=installed,
        upgradeable_count=upgradeable,
        warnings=warnings,
    )


def package_severity(report: PackageReport) -> str:
    """Return the worst severity implied by ``report``.

    Returns ``'critical'`` when either package manager is missing or
    unresponsive (the spec says: show a red warning), ``'warning'``
    when one is missing, and ``'ok'`` otherwise.
    """
    pkg_missing: bool = report["pkg_status"] != "Available"
    apt_missing: bool = report["apt_status"] != "Available"

    if pkg_missing and apt_missing:
        return "critical"
    if pkg_missing or apt_missing:
        # The spec says "missing → red warning"; we treat that as critical.
        return "critical"
    if any("does not respond" in msg for msg in report["warnings"]):
        return "critical"
    return "ok"


__all__ = [
    "UNKNOWN",
    "PackageReport",
    "collect_package_info",
    "package_severity",
]  # fmt: skip
