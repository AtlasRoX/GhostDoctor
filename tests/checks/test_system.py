"""Tests for ``checks/system.py`` — system information probes."""

from __future__ import annotations

import socket
from pathlib import Path
from unittest.mock import patch

import pytest

from ghostdoctor.checks.system import (
    UNKNOWN,
    _get_kernel_version,
    _get_machine_type,
    _get_python_version,
    _get_uptime,
    collect_system_info,
)


# ---------------------------------------------------------------------------
# collect_system_info — shape + sentinel behaviour
# ---------------------------------------------------------------------------


_EXPECTED_KEYS: tuple[str, ...] = (
    "Operating System",
    "Android Version",
    "Kernel",
    "Architecture",
    "Machine Type",
    "Python",
    "User",
    "Hostname",
    "Working Directory",
    "Current Time",
    "Uptime",
)


def test_collect_system_info_returns_all_expected_keys() -> None:
    report = collect_system_info()
    for key in _EXPECTED_KEYS:
        assert key in report, f"missing key: {key}"
    assert len(report) == len(_EXPECTED_KEYS)


def test_collect_system_info_all_values_are_strings() -> None:
    report = collect_system_info()
    for key, value in report.items():
        assert isinstance(value, str), f"{key!r} is not a string"


def test_collect_system_info_never_returns_empty_strings() -> None:
    # Empty strings would render as blank rows; the spec mandates "Unknown"
    # or a real value.
    report = collect_system_info()
    for key, value in report.items():
        assert value != "", f"{key!r} is empty"


# ---------------------------------------------------------------------------
# Probes with easy-to-fake inputs.
# ---------------------------------------------------------------------------


def test_get_python_version_returns_three_dotted_components() -> None:
    version = _get_python_version()
    parts: list[str] = version.split(".")
    assert len(parts) == 3
    assert all(part.isdigit() for part in parts)


def test_get_kernel_version_prefers_proc_version(tmp_path: Path) -> None:
    fake_proc: Path = tmp_path / "proc-version"
    fake_proc.write_text("Linux version 6.1.0-test (tester@host)\n", encoding="utf-8")
    with patch("ghostdoctor.checks.system.Path", wraps=Path) as mocked_path:
        # First call should resolve to our fake proc file.
        mocked_path.side_effect = lambda *args, **kwargs: (
            fake_proc
            if args and str(args[0]) == "/proc/version"
            else Path(*args, **kwargs)
        )
        # The function uses Path("/proc/version") directly; mocking Path is
        # fragile. Instead, monkey-patch _read_text_file.
    with patch(
        "ghostdoctor.checks.system._read_text_file",
        return_value="Linux version 6.1.0-test",
    ):
        assert _get_kernel_version() == "Linux version 6.1.0-test"


def test_get_kernel_version_falls_back_to_unknown(tmp_path: Path) -> None:
    # When both /proc/version is missing and platform.release() raises,
    # the kernel field should be "Unknown".
    with patch("ghostdoctor.checks.system._read_text_file", return_value=None):
        with patch(
            "ghostdoctor.checks.system.platform.release",
            side_effect=RuntimeError("boom"),
        ):
            assert _get_kernel_version() == UNKNOWN


# ---------------------------------------------------------------------------
# Uptime parsing.
# ---------------------------------------------------------------------------


def test_get_uptime_parses_proc_uptime(tmp_path: Path) -> None:
    fake_proc: Path = tmp_path / "uptime"
    fake_proc.write_text("12345.67 9876.54\n", encoding="utf-8")
    with patch("ghostdoctor.checks.system.Path", wraps=Path) as mocked:
        mocked.side_effect = lambda *args, **kwargs: (
            fake_proc
            if args and str(args[0]) == "/proc/uptime"
            else Path(*args, **kwargs)
        )
        # Same fragility — fall back to patching _read_text_file.
    with patch(
        "ghostdoctor.checks.system._read_text_file", return_value="12345.67 9876.54"
    ):
        assert _get_uptime() == "12345s"


def test_get_uptime_returns_unknown_when_proc_missing() -> None:
    with patch("ghostdoctor.checks.system._read_text_file", return_value=None):
        assert _get_uptime() == UNKNOWN


def test_get_uptime_returns_unknown_when_proc_garbage() -> None:
    with patch(
        "ghostdoctor.checks.system._read_text_file", return_value="not-a-number"
    ):
        assert _get_uptime() == UNKNOWN


# ---------------------------------------------------------------------------
# Machine type / platform fallbacks.
# ---------------------------------------------------------------------------


def test_get_machine_type_prefers_uname_m() -> None:
    with patch("ghostdoctor.checks.system._run_shell", return_value="aarch64"):
        assert _get_machine_type() == "aarch64"


def test_get_machine_type_falls_back_to_platform() -> None:
    with patch("ghostdoctor.checks.system._run_shell", return_value=None):
        with patch(
            "ghostdoctor.checks.system.platform.processor", return_value="arm64"
        ):
            assert _get_machine_type() == "arm64"


def test_get_machine_type_unknown_when_all_fail() -> None:
    with patch("ghostdoctor.checks.system._run_shell", return_value=None):
        with patch(
            "ghostdoctor.checks.system.platform.processor", side_effect=RuntimeError
        ):
            assert _get_machine_type() == UNKNOWN


# ---------------------------------------------------------------------------
# Hostname fallback chain.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "primary, secondary, expected",
    [
        ("host-a", "host-b", "host-a"),
        ("", "host-b", UNKNOWN),  # empty primary short-circuits; secondary unused
        ("host-a", "", "host-a"),  # non-empty primary wins even if secondary is empty
    ],
)
def test_hostname_chain(
    monkeypatch: pytest.MonkeyPatch,
    primary: str,
    secondary: str,
    expected: str,
) -> None:
    monkeypatch.setattr(socket, "gethostname", lambda: primary)
    monkeypatch.setattr("platform.node", lambda: secondary)
    assert collect_system_info()["Hostname"] == expected
