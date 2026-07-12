"""Git Environment health check.

Inspects the Git installation: binary path, version, configured
``user.name`` / ``user.email``, presence of a global ``~/.gitconfig``,
and whether an SSH public key exists. Read-only -- never modifies any
file or git config.

All subprocess calls go through ``utils.process.run_command`` so there
is no duplicated command-execution logic. Never prints.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final, TypedDict

from ghostdoctor.utils.process import (
    CommandResult,
    command_exists,
    executable_path,
    run_command,
)

# Sentinel value used for any field whose probe failed.
UNKNOWN: str = "Unknown"

# SSH key filenames we look for, in order of preference.
_SSH_KEY_CANDIDATES: Final[tuple[str, ...]] = ("id_ed25519.pub", "id_rsa.pub")

# Timeouts for each git subprocess.
_VERSION_TIMEOUT_S: Final[float] = 3.0
_CONFIG_TIMEOUT_S: Final[float] = 3.0


# ---------------------------------------------------------------------------
# Typed return value.
# ---------------------------------------------------------------------------


class GitReport(TypedDict):
    """Typed return value of ``collect_git_info``.

    All display fields are strings; advisory messages live in
    ``warnings``. Keys are identifier-safe; the CLI maps them to
    human labels before rendering.
    """

    git_status: str  # "Available" | "Missing" | "Unknown"
    version: str  # e.g. "2.49.0"
    executable: str  # absolute path
    user_name: str  # configured user.name, or "Not Set" / "Unknown"
    user_email: str  # configured user.email, or "Not Set" / "Unknown"
    ssh_key: str  # public-key filename when found, else "Not Found"
    global_config: str  # "Exists" | "Not Found" | "Unknown"
    warnings: list[str]


# ---------------------------------------------------------------------------
# Probe helpers.
# ---------------------------------------------------------------------------


def _parse_git_version(raw: str) -> str:
    """Parse ``'git version 2.49.0.windows.1'`` → ``'2.49.0'``.

    Strips the ``git version `` prefix and any platform-specific
    suffix (``.windows.1``, ``.apple``, etc.) so the rendered version
    is portable.
    """
    if not raw:
        return UNKNOWN
    line: str = raw.strip().splitlines()[0] if raw.strip() else ""
    if line.lower().startswith("git version "):
        line = line[len("git version ") :]
    # Take only the leading numeric component: "2.49.0.windows.1" -> "2.49.0"
    parts: list[str] = line.split(".")
    numeric: list[str] = []
    for part in parts:
        # Accept only digits-as-prefix; stop at the first non-numeric char.
        digits: str = ""
        for char in part:
            if char.isdigit():
                digits += char
            else:
                break
        if digits:
            numeric.append(digits)
        else:
            break
    return ".".join(numeric) if numeric else UNKNOWN


def _git_config_get(key: str) -> str:
    """Return the global ``git config`` value for ``key``.

    Returns ``"Not Set"`` when the key is unset (git exits non-zero),
    ``"Unknown"`` on any other failure (timeout, binary missing).
    """
    if not command_exists("git"):
        return UNKNOWN
    result: CommandResult = run_command(
        ["git", "config", "--global", "--get", key],
        timeout=_CONFIG_TIMEOUT_S,
    )
    if result.not_found or result.timed_out:
        return UNKNOWN
    if not result.ok:
        # Non-zero exit + captured stderr -- the standard "no value" case
        # is exit code 1 with empty stdout.
        if not result.stdout:
            return "Not Set"
        return UNKNOWN
    value: str = result.stdout.strip()
    return value if value else "Not Set"


def _global_config_path() -> Path:
    """Locate the global ``~/.gitconfig`` regardless of platform.

    Honours ``$XDG_CONFIG_HOME/git/config`` first (modern Linux) and
    falls back to ``~/.gitconfig`` (the universal default git uses).
    """
    xdg: str | None = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        candidate: Path = Path(xdg) / "git" / "config"
        if candidate.exists():
            return candidate
    return Path(os.path.expanduser("~")) / ".gitconfig"


def _ssh_dir() -> Path:
    """Return the path of the user's ``.ssh`` directory."""
    return Path(os.path.expanduser("~")) / ".ssh"


def _find_ssh_key() -> str:
    """Return the first SSH public-key filename found, or ``"Not Found"``.

    Checks ``id_ed25519.pub`` first, then ``id_rsa.pub``. The returned
    string is just the filename (e.g. ``id_ed25519.pub``) -- the
    absolute path is rendered separately by the caller.
    """
    ssh: Path = _ssh_dir()
    if not ssh.exists() or not ssh.is_dir():
        return "Not Found"
    for candidate in _SSH_KEY_CANDIDATES:
        key_file: Path = ssh / candidate
        if key_file.is_file():
            return candidate
    return "Not Found"


def _ssh_key_path() -> str:
    """Return the absolute path of the located SSH public key, or ``UNKNOWN``."""
    found: str = _find_ssh_key()
    if found == "Not Found":
        return UNKNOWN
    return str(_ssh_dir() / found)


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------


def collect_git_info() -> GitReport:
    """Collect every Git probe and return a ``GitReport``.

    Read-only: never calls ``git config --global --set`` or modifies
    any file.
    """
    warnings: list[str] = []

    # Git binary + version.
    if not command_exists("git"):
        return GitReport(
            git_status="Missing",
            version=UNKNOWN,
            executable=UNKNOWN,
            user_name=UNKNOWN,
            user_email=UNKNOWN,
            ssh_key="Not Found",
            global_config=UNKNOWN,
            warnings=["git is not installed."],
        )

    executable: str = executable_path("git")
    version_result: CommandResult = run_command(
        ["git", "--version"], timeout=_VERSION_TIMEOUT_S
    )
    if version_result.ok and version_result.stdout:
        version: str = _parse_git_version(version_result.stdout)
    else:
        version = UNKNOWN
    git_status: str = "Available" if version != UNKNOWN else "Missing"

    # user.name / user.email.
    user_name: str = _git_config_get("user.name")
    user_email: str = _git_config_get("user.email")
    if user_name in (UNKNOWN, "Not Set"):
        warnings.append("git user.name is not configured globally.")
    if user_email in (UNKNOWN, "Not Set"):
        warnings.append("git user.email is not configured globally.")

    # Global gitconfig.
    cfg_path: Path = _global_config_path()
    try:
        global_config: str = "Exists" if cfg_path.is_file() else "Not Found"
    except OSError:
        global_config = UNKNOWN

    # SSH public key.
    ssh_key: str = _find_ssh_key()
    if ssh_key == "Not Found":
        warnings.append(
            "No SSH public key found in ~/.ssh (looked for id_ed25519.pub, id_rsa.pub)."
        )

    # Compose a derived path field for the SSH key (kept inside the
    # warnings bookkeeping; the rendered table uses _ssh_key_path()).
    _ = _ssh_key_path()  # currently unused but kept for symmetry/future use

    return GitReport(
        git_status=git_status,
        version=version,
        executable=executable,
        user_name=user_name,
        user_email=user_email,
        ssh_key=ssh_key,
        global_config=global_config,
        warnings=warnings,
    )


def git_severity(report: GitReport) -> str:
    """Return the worst severity implied by ``report``.

    ``'critical'`` when git itself is missing; ``'warning'`` when git
    is installed but ``user.name``/``user.email`` are unset or no SSH
    key is found; ``'ok'`` otherwise.
    """
    if report["git_status"] == "Missing":
        return "critical"
    for msg in report["warnings"]:
        if "not installed" in msg:
            return "critical"
    if report["user_name"] in (UNKNOWN, "Not Set"):
        return "warning"
    if report["user_email"] in (UNKNOWN, "Not Set"):
        return "warning"
    if report["ssh_key"] == "Not Found":
        return "warning"
    return "ok"


__all__ = [
    "UNKNOWN",
    "GitReport",
    "collect_git_info",
    "git_severity",
]  # fmt: skip
