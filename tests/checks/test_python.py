"""Tests for ``checks/python.py`` — interpreter / pip / venv probes."""

from __future__ import annotations

import os
import sys
from unittest.mock import patch

import pytest

from ghostdoctor.checks.python import (
    _can_import,
    _is_in_venv,
    _module_path,
    _virtual_env_name,
    collect_python_info,
    python_severity,
)
from ghostdoctor.utils.process import CommandResult


# ---------------------------------------------------------------------------
# _can_import / _module_path
# ---------------------------------------------------------------------------


def test_can_import_true_when_module_exists() -> None:
    with patch("builtins.__import__", return_value=object()):
        assert _can_import("anything") is True


def test_can_import_false_on_exception() -> None:
    with patch("builtins.__import__", side_effect=ImportError):
        assert _can_import("nope") is False


def test_module_path_returns_file_when_present() -> None:
    class _FakeMod:
        __file__ = "/tmp/fake.py"

    with patch("builtins.__import__", return_value=_FakeMod()):
        assert _module_path("anything") == "/tmp/fake.py"


def test_module_path_returns_none_when_missing() -> None:
    with patch("builtins.__import__", side_effect=ImportError):
        assert _module_path("nope") is None


# ---------------------------------------------------------------------------
# _is_in_venv / _virtual_env_name
# ---------------------------------------------------------------------------


def test_is_in_venv_false_when_prefixes_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "prefix", "/usr")
    monkeypatch.setattr(sys, "base_prefix", "/usr")
    assert _is_in_venv() is False


def test_is_in_venv_true_when_prefixes_differ(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "prefix", "/venv/bin")
    monkeypatch.setattr(sys, "base_prefix", "/usr")
    assert _is_in_venv() is True


def test_virtual_env_name_uses_env_var(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "prefix", "/venv/bin")
    monkeypatch.setattr(sys, "base_prefix", "/usr")
    monkeypatch.setenv("VIRTUAL_ENV", "/home/user/.venvs/my-project")
    assert _virtual_env_name() == "my-project"


def test_virtual_env_name_falls_back_to_prefix_basename(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "prefix", "/home/user/.venvs/my-project")
    monkeypatch.setattr(sys, "base_prefix", "/usr")
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    assert _virtual_env_name() == "my-project"


def test_virtual_env_name_returns_none_outside_venv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "prefix", "/usr")
    monkeypatch.setattr(sys, "base_prefix", "/usr")
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    assert _virtual_env_name() == "None"


# ---------------------------------------------------------------------------
# collect_python_info — happy path
# ---------------------------------------------------------------------------


def test_collect_python_info_full_stack() -> None:
    # Simulate a complete environment: pip + venv available, in a venv.
    class _FakeMod:
        __file__ = "/venv/lib/site.py"

    with patch("builtins.__import__", return_value=_FakeMod()):
        with patch("ghostdoctor.checks.python.sysconfig") as sc:
            sc.get_paths.return_value = {"purelib": "/venv/lib/site-packages"}
            with patch("ghostdoctor.checks.python.run_command") as mocked:
                mocked.return_value = CommandResult(
                    command=["python", "-m", "pip", "--version"],
                    returncode=0,
                    stdout="pip 26.1.1 from /x (python 3.13)",
                    stderr="",
                    timed_out=False,
                    not_found=False,
                )
                with patch("ghostdoctor.checks.python.sys") as fake_sys:
                    fake_sys.prefix = "/venv/bin"
                    fake_sys.base_prefix = "/usr"
                    fake_sys.version_info = sys.version_info
                    fake_sys.executable = "/usr/bin/python"
                    with patch.dict(os.environ, {}, clear=False):
                        os.environ.pop("VIRTUAL_ENV", None)
                        report = collect_python_info()

    assert report["python_status"] == "Available"
    assert report["pip_status"] == "Available"
    assert report["pip_version"] == "26.1.1"
    assert report["venv_status"] == "Available"
    assert report["executable"] == "/usr/bin/python"
    assert python_severity(report) == "ok"


# ---------------------------------------------------------------------------
# collect_python_info — missing pip / venv
# ---------------------------------------------------------------------------


def test_collect_python_info_missing_pip() -> None:
    with patch("ghostdoctor.checks.python._can_import", return_value=False):
        with patch("ghostdoctor.checks.python._module_path", return_value=None):
            report = collect_python_info()

    assert report["pip_status"] == "Missing"
    assert any("pip" in msg for msg in report["warnings"])
    assert python_severity(report) == "warning"


def test_collect_python_info_missing_venv() -> None:
    # pip importable but venv / ensurepip not.
    class _FakeMod:
        __file__ = "/x.py"

    def fake_can_import(name: str) -> bool:
        return name == "pip"

    with patch("ghostdoctor.checks.python._can_import", side_effect=fake_can_import):
        with patch("ghostdoctor.checks.python._module_path", return_value=None):
            with patch("ghostdoctor.checks.python.run_command") as mocked:
                mocked.return_value = CommandResult(
                    command=["python", "-m", "pip", "--version"],
                    returncode=0,
                    stdout="pip 1.0 from /x",
                    stderr="",
                    timed_out=False,
                    not_found=False,
                )
                report = collect_python_info()

    assert report["pip_status"] == "Available"
    assert report["venv_status"] == "Missing"
    assert python_severity(report) == "warning"


# ---------------------------------------------------------------------------
# Old Python warning
# ---------------------------------------------------------------------------


def test_old_python_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    class _OldVersionInfo:
        major = 3
        minor = 8
        micro = 0

    monkeypatch.setattr(sys, "version_info", _OldVersionInfo())
    monkeypatch.setattr(sys, "executable", "/usr/bin/python")
    with patch("ghostdoctor.checks.python._can_import", return_value=False):
        with patch("ghostdoctor.checks.python._module_path", return_value=None):
            report = collect_python_info()

    assert any("older than" in msg for msg in report["warnings"])
    assert python_severity(report) == "warning"
