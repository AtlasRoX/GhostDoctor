"""Per-category recommendation helpers.

Each ``recommendations_for_*`` function inspects one checker report and
returns a list of human-readable fix suggestions. These strings are
deduplicated and rendered verbatim by the Health Score summary block
in ``commands/check.py`` and the Markdown/JSON reports in
``reports/generator.py``.

The functions are intentionally pure: they take a TypedDict (or plain
``dict`` for the System report) and return a ``list[str]``. They never
print, never mutate the report, and never raise.
"""

from __future__ import annotations

from ghostdoctor.checks.git import GitReport
from ghostdoctor.checks.network import NetworkReport
from ghostdoctor.checks.node import NodeReport
from ghostdoctor.checks.packages import PackageReport
from ghostdoctor.checks.python import PythonReport
from ghostdoctor.checks.storage import StorageReport


# ---------------------------------------------------------------------------
# Sentinel value -- some checkers use this label when a probe fails.
# ---------------------------------------------------------------------------

_UNKNOWN: str = "Unknown"


# ---------------------------------------------------------------------------
# System -- the report is a plain ``dict[str, str]``.
# ---------------------------------------------------------------------------


def recommendations_for_system(report: dict[str, str]) -> list[str]:
    """Return recommendations for the System Information report."""
    recs: list[str] = []
    if report.get("Android Version") == _UNKNOWN:
        recs.append("Run inside Termux to surface Android version metadata.")
    if report.get("Uptime") == _UNKNOWN:
        recs.append(
            "Uptime unavailable; Linux-only probe (expected on non-Linux hosts)."
        )
    return recs


# ---------------------------------------------------------------------------
# Storage.
# ---------------------------------------------------------------------------


def recommendations_for_storage(report: StorageReport) -> list[str]:
    """Return recommendations for the Storage Health report."""
    recs: list[str] = []
    try:
        free_pct_value: int = int(str(report.get("free_pct", "0")).rstrip("%"))
    except ValueError:
        free_pct_value = 100
    if free_pct_value < 5:
        recs.append("Free some storage -- disk is critically full.")
    elif free_pct_value < 10:
        recs.append("Free some storage -- disk is running low.")
    return recs


# ---------------------------------------------------------------------------
# Network.
# ---------------------------------------------------------------------------


def recommendations_for_network(report: NetworkReport) -> list[str]:
    """Return recommendations for the Network Health report."""
    recs: list[str] = []
    if report["status"] == "Offline":
        recs.append("Reconnect to the internet.")
    if report["status"] == "Degraded":
        recs.append("DNS resolution is failing; check your network configuration.")
    return recs


# ---------------------------------------------------------------------------
# Packages.
# ---------------------------------------------------------------------------


def recommendations_for_packages(report: PackageReport) -> list[str]:
    """Return recommendations for the Package Manager report."""
    recs: list[str] = []
    if report["pkg_status"] != "Available":
        recs.append("Install pkg to enable Termux package management.")
    if report["apt_status"] != "Available":
        recs.append("Install apt to enable Debian package management.")
    return recs


# ---------------------------------------------------------------------------
# Python.
# ---------------------------------------------------------------------------


def recommendations_for_python(report: PythonReport) -> list[str]:
    """Return recommendations for the Python Environment report."""
    recs: list[str] = []
    if report["pip_status"] != "Available":
        recs.append("Install pip to manage Python packages.")
    if report["venv_status"] != "Available":
        recs.append("Install the venv module to create isolated Python environments.")
    for msg in report["warnings"]:
        if "older than" in msg:
            recs.append("Upgrade Python to 3.10 or newer.")
    return recs


# ---------------------------------------------------------------------------
# Node.js.
# ---------------------------------------------------------------------------


def recommendations_for_node(report: NodeReport) -> list[str]:
    """Return recommendations for the Node.js Environment report."""
    recs: list[str] = []
    if report["node_status"] != "Available":
        recs.append("Install Node.js to enable JavaScript tooling.")
    if report["node_status"] == "Available" and report["npm_status"] != "Available":
        recs.append("Install npm alongside Node.js.")
    if report["node_status"] == "Available":
        if report["yarn_status"] != "Available":
            recs.append("Install yarn if you prefer it as a package manager.")
        if report["pnpm_status"] != "Available":
            recs.append("Install pnpm for fast, disk-efficient package installs.")
    return recs


# ---------------------------------------------------------------------------
# Git.
# ---------------------------------------------------------------------------


def recommendations_for_git(report: GitReport) -> list[str]:
    """Return recommendations for the Git Environment report."""
    recs: list[str] = []
    if report["git_status"] != "Available":
        recs.append("Install Git to enable version control.")
    if report["user_name"] in ("Not Set", _UNKNOWN):
        recs.append("Configure Git user name (git config --global user.name ...).")
    if report["user_email"] in ("Not Set", _UNKNOWN):
        recs.append("Configure Git email (git config --global user.email ...).")
    if report["ssh_key"] == "Not Found":
        recs.append("Generate an SSH key (ssh-keygen -t ed25519) for Git remotes.")
    return recs


__all__ = [
    "recommendations_for_git",
    "recommendations_for_network",
    "recommendations_for_node",
    "recommendations_for_packages",
    "recommendations_for_python",
    "recommendations_for_storage",
    "recommendations_for_system",
]  # fmt: skip
