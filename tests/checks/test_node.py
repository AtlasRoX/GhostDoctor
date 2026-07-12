"""Tests for ``checks/node.py`` — Node.js toolchain probes."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from ghostdoctor.checks.node import (
    UNKNOWN,
    _clean_version,
    collect_node_info,
    node_severity,
)
from ghostdoctor.utils.process import CommandResult


# ---------------------------------------------------------------------------
# _clean_version
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("v22.16.0", "22.16.0"),
        ("V22.16.0", "22.16.0"),
        ("  v22.16.0\n", "22.16.0"),
        ("22.16.0", "22.16.0"),
        ("", UNKNOWN),
    ],
)
def test_clean_version(raw: str, expected: str) -> None:
    assert _clean_version(raw) == expected


# ---------------------------------------------------------------------------
# collect_node_info — all missing
# ---------------------------------------------------------------------------


def test_all_missing_node_is_critical() -> None:
    with patch("ghostdoctor.checks.node.command_exists", return_value=False):
        with patch("ghostdoctor.checks.node.executable_path", return_value=UNKNOWN):
            report = collect_node_info()

    assert report["node_status"] == "Missing"
    assert report["npm_status"] == "Missing"
    assert report["npx_status"] == "Missing"
    assert report["pnpm_status"] == "Missing"
    assert node_severity(report) == "critical"
    assert any("node" in msg for msg in report["warnings"])


# ---------------------------------------------------------------------------
# collect_node_info — node present, npm missing
# ---------------------------------------------------------------------------


def test_node_present_without_npm_is_warning() -> None:
    ok = CommandResult(
        command=["node", "--version"],
        returncode=0,
        stdout="v20.0.0",
        stderr="",
        timed_out=False,
        not_found=False,
    )

    def fake_exists(name: str) -> bool:
        # Only node exists; npm / npx / optional tools don't.
        return name == "node"

    with patch("ghostdoctor.checks.node.command_exists", side_effect=fake_exists):
        with patch("ghostdoctor.checks.node.executable_path") as which:
            which.side_effect = lambda n: f"/usr/bin/{n}" if n == "node" else UNKNOWN
            with patch("ghostdoctor.checks.node.run_command", return_value=ok):
                report = collect_node_info()

    assert report["node_status"] == "Available"
    assert report["node_version"] == "20.0.0"
    assert report["npm_status"] == "Missing"
    assert node_severity(report) == "warning"


# ---------------------------------------------------------------------------
# collect_node_info — full stack available
# ---------------------------------------------------------------------------


def test_full_stack_all_available() -> None:
    ok = CommandResult(
        command=["x", "--version"],
        returncode=0,
        stdout="v1.0.0",
        stderr="",
        timed_out=False,
        not_found=False,
    )

    def fake_exists(name: str) -> bool:
        return name in ("node", "npm", "npx", "pnpm", "yarn", "bun")

    def fake_which(name: str) -> str | None:
        return f"/usr/bin/{name}" if fake_exists(name) else None

    with patch("ghostdoctor.checks.node.command_exists", side_effect=fake_exists):
        with patch(
            "ghostdoctor.checks.node.executable_path",
            side_effect=lambda n: fake_which(n) or UNKNOWN,
        ):
            with patch("ghostdoctor.checks.node.run_command", return_value=ok):
                report = collect_node_info()

    assert report["node_status"] == "Available"
    assert report["npm_status"] == "Available"
    assert report["npx_status"] == "Available"
    assert report["pnpm_status"] == "Available"
    assert report["yarn_status"] == "Available"
    assert report["bun_status"] == "Available"
    # Optional tools don't trigger warnings.
    assert report["warnings"] == []
    assert node_severity(report) == "ok"


# ---------------------------------------------------------------------------
# collect_node_info — node present but doesn't respond
# ---------------------------------------------------------------------------


def test_node_binary_present_but_unresponsive() -> None:
    fail = CommandResult(
        command=["node", "--version"],
        returncode=None,
        stdout="",
        stderr="",
        timed_out=True,
        not_found=False,
    )
    with patch("ghostdoctor.checks.node.command_exists", return_value=True):
        with patch(
            "ghostdoctor.checks.node.executable_path", return_value="/usr/bin/node"
        ):
            with patch("ghostdoctor.checks.node.run_command", return_value=fail):
                report = collect_node_info()

    # No successful --version → status flipped back to Missing.
    assert report["node_status"] == "Missing"
    assert report["node_version"] == UNKNOWN
    assert node_severity(report) == "critical"
