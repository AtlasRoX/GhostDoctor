"""Tests for ``checks/git.py`` — git binary, config, SSH key probes."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from ghostdoctor.checks.git import (
    UNKNOWN,
    _find_ssh_key,
    _git_config_get,
    _global_config_path,
    _parse_git_version,
    collect_git_info,
    git_severity,
)
from ghostdoctor.utils.process import CommandResult


# ---------------------------------------------------------------------------
# _parse_git_version
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("git version 2.49.0", "2.49.0"),
        ("git version 2.49.0.windows.1", "2.49.0"),
        ("git version 2.49.0.apple", "2.49.0"),
        ("", UNKNOWN),
        ("garbage", UNKNOWN),
    ],
)
def test_parse_git_version(raw: str, expected: str) -> None:
    assert _parse_git_version(raw) == expected


# ---------------------------------------------------------------------------
# _git_config_get
# ---------------------------------------------------------------------------


def test_git_config_get_returns_value_on_success() -> None:
    ok = CommandResult(
        command=["git", "config", "--get", "user.name"],
        returncode=0,
        stdout="Alice",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    with patch("ghostdoctor.checks.git.command_exists", return_value=True):
        with patch("ghostdoctor.checks.git.run_command", return_value=ok):
            assert _git_config_get("user.name") == "Alice"


def test_git_config_get_returns_not_set_on_empty_stdout() -> None:
    fail = CommandResult(
        command=["git", "config", "--get", "user.name"],
        returncode=1,
        stdout="",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    with patch("ghostdoctor.checks.git.command_exists", return_value=True):
        with patch("ghostdoctor.checks.git.run_command", return_value=fail):
            assert _git_config_get("user.name") == "Not Set"


def test_git_config_get_returns_unknown_on_timeout() -> None:
    timed_out = CommandResult(
        command=["git", "config", "--get", "user.name"],
        returncode=None,
        stdout="",
        stderr="",
        timed_out=True,
        not_found=False,
    )
    with patch("ghostdoctor.checks.git.command_exists", return_value=True):
        with patch("ghostdoctor.checks.git.run_command", return_value=timed_out):
            assert _git_config_get("user.name") == UNKNOWN


def test_git_config_get_returns_unknown_when_git_missing() -> None:
    with patch("ghostdoctor.checks.git.command_exists", return_value=False):
        assert _git_config_get("user.name") == UNKNOWN


# ---------------------------------------------------------------------------
# _global_config_path
# ---------------------------------------------------------------------------


def test_global_config_path_prefers_xdg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    xdg: Path = tmp_path / "xdg"
    cfg: Path = xdg / "git" / "config"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("[user]\n  name = Alice\n", encoding="utf-8")

    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    assert _global_config_path() == cfg


def test_global_config_path_falls_back_to_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    # On Windows os.path.expanduser reads USERPROFILE; on POSIX it reads HOME.
    # Set both — whichever the platform honours will be used.
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert _global_config_path() == tmp_path / ".gitconfig"


# ---------------------------------------------------------------------------
# _find_ssh_key
# ---------------------------------------------------------------------------


def test_find_ssh_key_prefers_ed25519(tmp_path: Path) -> None:
    ssh: Path = tmp_path / ".ssh"
    ssh.mkdir()
    (ssh / "id_rsa.pub").write_text("ssh-rsa AAAA\n", encoding="utf-8")
    (ssh / "id_ed25519.pub").write_text("ssh-ed25519 AAAA\n", encoding="utf-8")

    with patch("ghostdoctor.checks.git._ssh_dir", return_value=ssh):
        assert _find_ssh_key() == "id_ed25519.pub"


def test_find_ssh_key_returns_rsa_fallback(tmp_path: Path) -> None:
    ssh: Path = tmp_path / ".ssh"
    ssh.mkdir()
    (ssh / "id_rsa.pub").write_text("ssh-rsa AAAA\n", encoding="utf-8")

    with patch("ghostdoctor.checks.git._ssh_dir", return_value=ssh):
        assert _find_ssh_key() == "id_rsa.pub"


def test_find_ssh_key_not_found_when_dir_missing(tmp_path: Path) -> None:
    ssh: Path = tmp_path / ".ssh"
    with patch("ghostdoctor.checks.git._ssh_dir", return_value=ssh):
        assert _find_ssh_key() == "Not Found"


def test_find_ssh_key_not_found_when_no_keys(tmp_path: Path) -> None:
    ssh: Path = tmp_path / ".ssh"
    ssh.mkdir()
    with patch("ghostdoctor.checks.git._ssh_dir", return_value=ssh):
        assert _find_ssh_key() == "Not Found"


# ---------------------------------------------------------------------------
# collect_git_info — git missing
# ---------------------------------------------------------------------------


def test_collect_git_info_missing_is_critical() -> None:
    with patch("ghostdoctor.checks.git.command_exists", return_value=False):
        report = collect_git_info()

    assert report["git_status"] == "Missing"
    assert report["user_name"] == UNKNOWN
    assert report["user_email"] == UNKNOWN
    assert report["ssh_key"] == "Not Found"
    assert git_severity(report) == "critical"


# ---------------------------------------------------------------------------
# collect_git_info — happy path
# ---------------------------------------------------------------------------


def test_collect_git_info_happy_path(tmp_path: Path) -> None:
    ssh: Path = tmp_path / ".ssh"
    ssh.mkdir()
    (ssh / "id_ed25519.pub").write_text("ssh-ed25519 AAAA\n", encoding="utf-8")

    version_ok = CommandResult(
        command=["git", "--version"],
        returncode=0,
        stdout="git version 2.49.0",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    name_ok = CommandResult(
        command=["git", "config", "--get", "user.name"],
        returncode=0,
        stdout="Alice",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    email_ok = CommandResult(
        command=["git", "config", "--get", "user.email"],
        returncode=0,
        stdout="alice@example.com",
        stderr="",
        timed_out=False,
        not_found=False,
    )

    def fake_which(name: str) -> str | None:
        return "/usr/bin/git" if name == "git" else None

    with patch("ghostdoctor.checks.git.command_exists", return_value=True):
        with patch(
            "ghostdoctor.checks.git.executable_path",
            side_effect=lambda n: fake_which(n) or UNKNOWN,
        ):
            with patch("ghostdoctor.checks.git._ssh_dir", return_value=ssh):
                with patch("ghostdoctor.checks.git.run_command") as mocked:
                    # First call is --version, then user.name, then user.email.
                    mocked.side_effect = [version_ok, name_ok, email_ok]
                    report = collect_git_info()

    assert report["git_status"] == "Available"
    assert report["version"] == "2.49.0"
    assert report["user_name"] == "Alice"
    assert report["user_email"] == "alice@example.com"
    assert report["ssh_key"] == "id_ed25519.pub"
    assert git_severity(report) == "ok"


# ---------------------------------------------------------------------------
# collect_git_info — missing user.name triggers warning
# ---------------------------------------------------------------------------


def test_collect_git_info_unset_user_name() -> None:
    version_ok = CommandResult(
        command=["git", "--version"],
        returncode=0,
        stdout="git version 2.49.0",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    not_set = CommandResult(
        command=["git", "config", "--get", "user.name"],
        returncode=1,
        stdout="",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    email_ok = CommandResult(
        command=["git", "config", "--get", "user.email"],
        returncode=0,
        stdout="alice@example.com",
        stderr="",
        timed_out=False,
        not_found=False,
    )
    with patch("ghostdoctor.checks.git.command_exists", return_value=True):
        with patch(
            "ghostdoctor.checks.git.executable_path", return_value="/usr/bin/git"
        ):
            with patch("ghostdoctor.checks.git.run_command") as mocked:
                mocked.side_effect = [version_ok, not_set, email_ok]
                report = collect_git_info()

    assert report["user_name"] == "Not Set"
    assert any("user.name" in msg for msg in report["warnings"])
    assert git_severity(report) == "warning"
