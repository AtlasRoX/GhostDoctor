"""Tests for ``checks/packages.py`` — pkg / apt inspection probes."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from ghostdoctor.checks.packages import (
    UNKNOWN,
    _count_lines,
    collect_package_info,
    package_severity,
)
from ghostdoctor.utils.process import CommandResult


# ---------------------------------------------------------------------------
# _count_lines
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("", 0),
        ("\n", 0),
        ("pkg-a\npkg-b\npkg-c\n", 3),
        ("WARNING: foo\npkg-a\nListing...\npkg-b\nNOTE: bar\npkg-c\n", 3),
    ],
)
def test_count_lines_filters_headers(text: str, expected: int) -> None:
    assert _count_lines(text) == expected


# ---------------------------------------------------------------------------
# collect_package_info — both managers missing
# ---------------------------------------------------------------------------


def test_both_managers_missing_is_critical() -> None:
    with patch("ghostdoctor.checks.packages.command_exists", return_value=False):
        with patch("ghostdoctor.checks.packages.executable_path", return_value=UNKNOWN):
            report = collect_package_info()

    assert report["pkg_status"] == "Missing"
    assert report["apt_status"] == "Missing"
    assert report["installed_count"] == UNKNOWN
    assert report["upgradeable_count"] == UNKNOWN
    assert package_severity(report) == "critical"


# ---------------------------------------------------------------------------
# collect_package_info — present but unresponsive
# ---------------------------------------------------------------------------


def test_unresponsive_pkg_is_marked_missing() -> None:
    ok_result = CommandResult(
        command=["apt", "--version"],
        returncode=0,
        stdout="apt 2.0",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    fail_result = CommandResult(
        command=["pkg", "--version"],
        returncode=None,
        stdout="",
        stderr="",
        timed_out=True,
        not_found=False,
    )
    with patch("ghostdoctor.checks.packages.command_exists", return_value=True):
        with patch(
            "ghostdoctor.checks.packages.executable_path", return_value="/usr/bin/pkg"
        ):
            with patch("ghostdoctor.checks.packages.run_command") as mocked:
                # First two calls probe pkg/apt responsiveness.
                mocked.side_effect = [fail_result, ok_result, ok_result, ok_result]
                report = collect_package_info()

    assert report["pkg_status"] == "Missing"
    assert "does not respond" in " ".join(report["warnings"])
    assert package_severity(report) == "critical"


# ---------------------------------------------------------------------------
# collect_package_info — happy path
# ---------------------------------------------------------------------------


def test_happy_path_counts_packages() -> None:
    ok = CommandResult(
        command=["pkg", "list-installed"],
        returncode=0,
        stdout="pkg-a\npkg-b\npkg-c\n",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    upgradeable = CommandResult(
        command=["pkg", "list-upgradeable"],
        returncode=0,
        stdout="old-pkg\nnewer-pkg\n",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    with patch("ghostdoctor.checks.packages.command_exists", return_value=True):
        with patch(
            "ghostdoctor.checks.packages.executable_path", return_value="/usr/bin/pkg"
        ):
            with patch("ghostdoctor.checks.packages.run_command") as mocked:
                # pkg/apt version probes (2), installed (1), upgradeable (1).
                mocked.side_effect = [ok, ok, ok, upgradeable]
                report = collect_package_info()

    assert report["pkg_status"] == "Available"
    assert report["apt_status"] == "Available"
    assert report["installed_count"] == "3"
    assert report["upgradeable_count"] == "2"
    assert package_severity(report) == "ok"


# ---------------------------------------------------------------------------
# collect_package_info — only one manager missing → still critical
# ---------------------------------------------------------------------------


def test_only_one_missing_is_critical() -> None:
    ok = CommandResult(
        command=["pkg", "list-installed"],
        returncode=0,
        stdout="pkg-a\n",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    upgradeable = CommandResult(
        command=["pkg", "list-upgradeable"],
        returncode=0,
        stdout="",
        stderr="",
        timed_out=False,
        not_found=False,
    )

    def fake_which(name: str) -> str | None:
        if name == "pkg":
            return "/usr/bin/pkg"
        return None

    with patch("ghostdoctor.checks.packages.command_exists") as exists_mock:
        exists_mock.side_effect = lambda n: n == "pkg"
        with patch(
            "ghostdoctor.checks.packages.executable_path",
            side_effect=lambda n: fake_which(n) or UNKNOWN,
        ):
            with patch("ghostdoctor.checks.packages.run_command") as mocked:
                # Collect calls in order: pkg version probe, pkg list-installed,
                # pkg list-upgradeable. apt never queried.
                mocked.side_effect = [ok, ok, upgradeable]
                report = collect_package_info()

    assert report["pkg_status"] == "Available"
    assert report["apt_status"] == "Missing"
    assert package_severity(report) == "critical"
