"""Subprocess helpers for GhostDoctor.

Every external command the checkers run goes through ``run_command`` so
timeouts, stdout/stderr capture, and exception handling stay consistent.
This module deliberately has no globals beyond module-level constants.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Final

# Sensible defaults — short enough that a stuck process can't hang the
# CLI, long enough that a slow cold start (apt update, pkg update) still
# has a chance to finish.
DEFAULT_TIMEOUT_S: Final[float] = 5.0


class CommandResult:
    """The outcome of a single subprocess invocation.

    Attributes
    ----------
    command:
        The argv list that was executed (without shell expansion).
    returncode:
        The numeric exit code, or ``None`` when the process could not
        be launched (e.g. binary not found) or was killed by timeout.
    stdout:
        Captured stdout (already stripped of trailing whitespace), or
        ``""`` when nothing was captured.
    stderr:
        Captured stderr (already stripped), or ``""``.
    timed_out:
        True when the process exceeded ``timeout`` and was killed.
    not_found:
        True when the binary could not be located on PATH.
    """

    __slots__ = ("command", "returncode", "stdout", "stderr", "timed_out", "not_found")

    def __init__(
        self,
        command: list[str],
        returncode: int | None,
        stdout: str,
        stderr: str,
        timed_out: bool,
        not_found: bool,
    ) -> None:
        self.command: list[str] = command
        self.returncode: int | None = returncode
        self.stdout: str = stdout
        self.stderr: str = stderr
        self.timed_out: bool = timed_out
        self.not_found: bool = not_found

    @property
    def ok(self) -> bool:
        """True when the process exited with returncode 0."""
        return self.returncode == 0 and not self.timed_out and not self.not_found

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"CommandResult(cmd={self.command!r}, rc={self.returncode}, "
            f"timed_out={self.timed_out}, not_found={self.not_found})"
        )


def command_exists(name: str) -> bool:
    """Return True when ``name`` resolves to an executable on PATH.

    Pure-path lookup; does not actually invoke the binary.
    """
    return shutil.which(name) is not None


# Sentinel value returned by ``executable_path`` when the binary
# cannot be resolved. The checkers render it as "Unknown" in tables.
_PATH_UNKNOWN: Final[str] = "Unknown"


def executable_path(name: str) -> str:
    """Return the absolute path of ``name`` or ``"Unknown"``.

    Pure-path lookup; does not actually invoke the binary. Used by
    every checker that needs to display "where is this tool installed"
    in its section.
    """
    path: str | None = shutil.which(name)
    return path if path else _PATH_UNKNOWN


def run_command(
    command: list[str],
    *,
    timeout: float = DEFAULT_TIMEOUT_S,
    input_text: str | None = None,
) -> CommandResult:
    """Run ``command`` safely and return a :class:`CommandResult`.

    ``shell=True`` is never used — every argument is passed as a
    separate list element so shell metacharacters can't be interpreted.
    All exceptions are caught and converted to a sentinel
    ``CommandResult`` so callers can branch on flags instead of
    wrapping every call in try/except.
    """
    if not command:
        # Defensive: an empty argv is always a programming error,
        # but the helper must never crash the CLI.
        return CommandResult(
            command=[],
            returncode=None,
            stdout="",
            stderr="",
            timed_out=False,
            not_found=True,
        )

    binary: str | None = shutil.which(command[0])
    if binary is None:
        return CommandResult(
            command=list(command),
            returncode=None,
            stdout="",
            stderr="",
            timed_out=False,
            not_found=True,
        )

    # Windows quirk: ``shutil.which`` honours PATHEXT, so a ``.CMD`` or
    # ``.BAT`` shows up as ``binary``, but ``subprocess.run`` cannot
    # execute a batch script directly without ``shell=True`` (which we
    # refuse to use for safety). Bridge the gap by routing through
    # ``cmd.exe /c`` only when the resolved binary is a batch file.
    argv: list[str] = list(command)
    is_windows_batch: bool = os.name == "nt" and binary.lower().endswith(
        (".cmd", ".bat")
    )
    if is_windows_batch:
        # Pass the binary path verbatim — ``cmd.exe``'s own argv parser
        # handles spaces in the path correctly when it is the first
        # non-flag argument after ``/c``. Every user argument remains
        # its own argv element so shell metacharacters are not
        # interpreted.
        argv = ["cmd", "/c", binary, *command[1:]]

    try:
        completed: subprocess.CompletedProcess[str] = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            input=input_text,
        )
    except subprocess.TimeoutExpired as exc:
        # Partial output may be available; surface what we have.
        partial_stdout: str = (
            exc.stdout.decode("utf-8", errors="replace").strip()
            if isinstance(exc.stdout, (bytes, bytearray))
            else (exc.stdout or "").strip()
        )
        partial_stderr: str = (
            exc.stderr.decode("utf-8", errors="replace").strip()
            if isinstance(exc.stderr, (bytes, bytearray))
            else (exc.stderr or "").strip()
        )
        return CommandResult(
            command=list(command),
            returncode=None,
            stdout=partial_stdout,
            stderr=partial_stderr,
            timed_out=True,
            not_found=False,
        )
    except (OSError, ValueError) as exc:
        # Process could not be launched or another fatal error.
        return CommandResult(
            command=list(command),
            returncode=None,
            stdout="",
            stderr=str(exc),
            timed_out=False,
            not_found=False,
        )

    return CommandResult(
        command=list(command),
        returncode=completed.returncode,
        stdout=(completed.stdout or "").strip(),
        stderr=(completed.stderr or "").strip(),
        timed_out=False,
        not_found=False,
    )


__all__ = [
    "DEFAULT_TIMEOUT_S",
    "CommandResult",
    "command_exists",
    "executable_path",
    "run_command",
]  # fmt: skip
