"""Tests for ``checks/storage.py`` — disk-usage and Termux permission probes."""

from __future__ import annotations

import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from ghostdoctor.checks.storage import (
    UNKNOWN,
    _home_dir,
    _is_termux,
    _safe_disk_usage,
    _storage_permission_status,
    collect_storage_info,
    storage_severity,
)


# ---------------------------------------------------------------------------
# _is_termux / _home_dir
# ---------------------------------------------------------------------------


def test_is_termux_true_via_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANDROID_ROOT", "/system")
    assert _is_termux() is True


def test_is_termux_false_on_desktop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANDROID_ROOT", raising=False)
    with patch("ghostdoctor.checks.storage.Path.exists", return_value=False):
        assert _is_termux() is False


def test_home_dir_uses_termux_home_if_present(tmp_path: Path) -> None:
    fake_termux: Path = tmp_path / "termux-home"
    fake_termux.mkdir()
    with patch("ghostdoctor.checks.storage._TERMUX_HOME", str(fake_termux)):
        assert _home_dir() == fake_termux


def test_home_dir_falls_back_to_path_home(tmp_path: Path) -> None:
    # When Termux home doesn't exist, _home_dir() should call Path.home().
    missing: Path = tmp_path / "missing"
    with patch("ghostdoctor.checks.storage._TERMUX_HOME", str(missing)):
        with patch("ghostdoctor.checks.storage.Path.home", return_value=tmp_path):
            assert _home_dir() == tmp_path


# ---------------------------------------------------------------------------
# _safe_disk_usage
# ---------------------------------------------------------------------------


def test_safe_disk_usage_returns_tuple() -> None:
    usage = shutil.usage = type("U", (), {"total": 1000, "used": 400, "free": 600})()
    with patch("ghostdoctor.checks.storage.shutil.disk_usage", return_value=usage):
        assert _safe_disk_usage(Path("/")) == (1000, 400, 600)


def test_safe_disk_usage_returns_none_on_oserror() -> None:
    with patch(
        "ghostdoctor.checks.storage.shutil.disk_usage", side_effect=OSError("nope")
    ):
        assert _safe_disk_usage(Path("/")) is None


# ---------------------------------------------------------------------------
# collect_storage_info — happy path
# ---------------------------------------------------------------------------


def test_collect_storage_info_happy_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANDROID_ROOT", raising=False)

    with patch(
        "ghostdoctor.checks.storage._safe_disk_usage", return_value=(1000, 400, 600)
    ):
        with patch("ghostdoctor.checks.storage._is_termux", return_value=False):
            with patch(
                "ghostdoctor.checks.storage._storage_permission_status",
                return_value=UNKNOWN,
            ):
                report = collect_storage_info()

    assert report["termux_storage_permission"] == UNKNOWN
    # 600/1000 = 60%
    assert report["free_pct"] == "60%"
    # Warnings list should be empty: 60% free is above all thresholds.
    assert report["warnings"] == []
    assert storage_severity(report) == "ok"


# ---------------------------------------------------------------------------
# collect_storage_info — severity thresholds
# ---------------------------------------------------------------------------


def test_warning_when_free_below_10_percent() -> None:
    # 8% free → warning
    with patch(
        "ghostdoctor.checks.storage._safe_disk_usage", return_value=(1000, 920, 80)
    ):
        with patch("ghostdoctor.checks.storage._is_termux", return_value=False):
            with patch(
                "ghostdoctor.checks.storage._storage_permission_status",
                return_value=UNKNOWN,
            ):
                report = collect_storage_info()

    assert any(msg.startswith("Warning") for msg in report["warnings"])
    assert storage_severity(report) == "warning"


def test_critical_when_free_below_5_percent() -> None:
    # 3% free → critical
    with patch(
        "ghostdoctor.checks.storage._safe_disk_usage", return_value=(1000, 970, 30)
    ):
        with patch("ghostdoctor.checks.storage._is_termux", return_value=False):
            with patch(
                "ghostdoctor.checks.storage._storage_permission_status",
                return_value=UNKNOWN,
            ):
                report = collect_storage_info()

    assert any(msg.startswith("Critical") for msg in report["warnings"])
    assert storage_severity(report) == "critical"


def test_unknown_severity_when_disk_unreadable() -> None:
    with patch("ghostdoctor.checks.storage._safe_disk_usage", return_value=None):
        with patch("ghostdoctor.checks.storage._is_termux", return_value=False):
            with patch(
                "ghostdoctor.checks.storage._storage_permission_status",
                return_value=UNKNOWN,
            ):
                report = collect_storage_info()

    assert report["total_space"] == UNKNOWN
    assert report["used"] == UNKNOWN
    assert report["free"] == UNKNOWN
    assert storage_severity(report) == "unknown"


# ---------------------------------------------------------------------------
# Termux permission detection
# ---------------------------------------------------------------------------


def test_storage_permission_granted_when_dir_listable(tmp_path: Path) -> None:
    with patch("ghostdoctor.checks.storage._is_termux", return_value=True):
        with patch(
            "ghostdoctor.checks.storage._termux_storage_path", return_value=tmp_path
        ):
            (tmp_path / "Documents").mkdir()
            assert _storage_permission_status() == "Granted"


def test_storage_permission_not_granted_when_dir_empty(tmp_path: Path) -> None:
    with patch("ghostdoctor.checks.storage._is_termux", return_value=True):
        with patch(
            "ghostdoctor.checks.storage._termux_storage_path", return_value=tmp_path
        ):
            assert _storage_permission_status() == "Not Granted"


def test_storage_permission_not_granted_when_dir_missing(tmp_path: Path) -> None:
    target: Path = tmp_path / "missing"
    with patch("ghostdoctor.checks.storage._is_termux", return_value=True):
        with patch(
            "ghostdoctor.checks.storage._termux_storage_path", return_value=target
        ):
            assert _storage_permission_status() == "Not Granted"


def test_storage_permission_unknown_when_not_in_termux() -> None:
    with patch("ghostdoctor.checks.storage._is_termux", return_value=False):
        assert _storage_permission_status() == UNKNOWN
