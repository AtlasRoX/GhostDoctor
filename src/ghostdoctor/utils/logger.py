"""Application logging for GhostDoctor.

A thin, opinionated wrapper around the stdlib ``logging`` module:

* One process-wide logger rooted at ``"ghostdoctor"`` with a rotating
  file handler (midnight rollover, 7-day retention).
* On the first call, the handler is attached *exactly once*; later
  calls return the same ``Logger`` object.
* If the log directory can't be created (read-only filesystem, locked
  Windows profile), file logging silently degrades to a ``NullHandler``
  and a single yellow warning is printed via ``utils.console``.

The module deliberately does not talk to the network, the
subprocess layer, or any business logic. Other modules obtain their
own named logger with ``logging.getLogger("ghostdoctor.<module>")``
(no plumbing change required) so future parts can opt in.

Public surface
--------------
* :func:`log_dir`      -- absolute path of the log directory.
* :func:`get_logger`   -- obtain the process-wide ``ghostdoctor`` logger.
* :func:`tail_log`     -- read the most recent log lines (used by
                          ``ghostdoctor logs``).
* :func:`current_log_file` -- absolute path of today's log file.
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from pathlib import Path
from typing import Final

# ---------------------------------------------------------------------------
# Constants.
# ---------------------------------------------------------------------------

# Root logger name used throughout the project. Submodules grab child
# loggers via ``getLogger("ghostdoctor.<module>")`` so their messages
# inherit the same handler configuration.
_ROOT_LOGGER_NAME: Final[str] = "ghostdoctor"

# Active-log filename inside the log directory. Rotation renames the
# active file by appending a date suffix.
_ACTIVE_LOG_FILENAME: Final[str] = "ghostdoctor.log"

# Rotation policy: roll over at local midnight, keep 7 days of history.
_ROTATION_WHEN: Final[str] = "midnight"
_ROTATION_BACKUP_COUNT: Final[int] = 7

# Single-line format string. ``exc_info=True`` emits the multi-line
# traceback block underneath, indented by the formatter.
_LOG_FORMAT: Final[str] = (
    "%(asctime)s %(levelname)-8s %(name)s.%(funcName)s %(message)s"
)
_DATE_FORMAT: Final[str] = "%Y-%m-%d %H:%M:%S"

# Marker attribute used to detect "handler already attached" on the
# Logger object. Kept unique enough not to clash with stdlib internals.
_HANDLER_ATTACHED_FLAG: Final[str] = "_ghostdoctor_handler_attached"


# ---------------------------------------------------------------------------
# Path resolution.
# ---------------------------------------------------------------------------


def log_dir() -> Path:
    """Return the absolute path of the log directory.

    Creates nothing on disk -- callers (``get_logger``, ``tail_log``)
    are responsible for mkdir. We honour the conventional locations:

    * Linux / macOS: ``$XDG_CACHE_HOME/ghostdoctor/logs`` (fallback
      ``~/.cache/ghostdoctor/logs`` -- matches the spec verbatim).
    * Windows: ``%LOCALAPPDATA%\\GhostDoctor\\logs``.
    """
    if sys.platform == "win32":
        base: Path = (
            Path(
                os.environ.get("LOCALAPPDATA")
                or os.environ.get("APPDATA")
                or str(Path.home())
            )
            / "GhostDoctor"
        )
    else:
        base = (
            Path(os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache"))
            / "ghostdoctor"
        )
    return base / "logs"


def current_log_file() -> Path:
    """Return the absolute path of today's active log file."""
    return log_dir() / _ACTIVE_LOG_FILENAME


# ---------------------------------------------------------------------------
# Handler construction.
# ---------------------------------------------------------------------------

# Tracks whether the "file logging disabled" warning has already been
# printed in this process. The list wrapper is mutable across imports
# (a plain bool would be reset when the module is re-imported).
_warning_printed: list[bool] = []


def _warn_file_logging_disabled(reason: str) -> None:
    """Print a single yellow warning when file logging can't be set up.

    The module-level list tracks whether we've already printed; the
    user only sees the warning once per process even if multiple
    modules call ``get_logger()``.
    """
    if _warning_printed:
        return
    _warning_printed.append(True)
    # Local import keeps utils/logger dependency-light and avoids a
    # circular import with utils.console.
    from utils.console import print_warning

    print_warning(f"File logging disabled: {reason}\nContinuing without on-disk logs.")


def _build_handler() -> logging.handlers.TimedRotatingFileHandler | None:
    """Construct the rotating file handler.

    Returns ``None`` if the log directory can't be created or the
    file can't be opened -- the caller will fall back to a
    ``NullHandler`` so the application keeps running.
    """
    directory: Path = log_dir()
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except (OSError, PermissionError) as exc:
        _warn_file_logging_disabled(f"could not create {directory} ({exc})")
        return None

    target: Path = directory / _ACTIVE_LOG_FILENAME
    try:
        handler = logging.handlers.TimedRotatingFileHandler(
            filename=str(target),
            when=_ROTATION_WHEN,
            backupCount=_ROTATION_BACKUP_COUNT,
            encoding="utf-8",
            delay=True,
        )
    except (OSError, PermissionError) as exc:
        _warn_file_logging_disabled(f"could not open {target} ({exc})")
        return None

    handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    handler.suffix = "%Y-%m-%d"  # rotated file name: ghostdoctor.log.2026-07-11
    return handler


# ---------------------------------------------------------------------------
# Logger accessor (the public API).
# ---------------------------------------------------------------------------


def get_logger() -> logging.Logger:
    """Return the process-wide ``ghostdoctor`` logger.

    The rotating file handler is attached on the first call. Every
    subsequent call returns the same ``Logger`` without adding new
    handlers. On permission / filesystem failure we attach a
    ``NullHandler`` instead so callers can keep using ``.info()`` etc.
    without re-implementing the failure path.
    """
    logger: logging.Logger = logging.getLogger(_ROOT_LOGGER_NAME)

    if getattr(logger, _HANDLER_ATTACHED_FLAG, False):
        return logger

    # Mute the noisy root logger: only ghostdoctor.* loggers emit.
    logger.setLevel(logging.INFO)
    logger.propagate = False

    handler = _build_handler()
    if handler is not None:
        logger.addHandler(handler)
    else:
        logger.addHandler(logging.NullHandler())

    # Mark attached so later calls are idempotent.
    setattr(logger, _HANDLER_ATTACHED_FLAG, True)
    return logger


# ---------------------------------------------------------------------------
# Reader (used by `ghostdoctor logs`).
# ---------------------------------------------------------------------------


def tail_log(n: int = 20) -> list[str]:
    """Return the last ``n`` lines from the active log file.

    Returns an empty list when the log directory or file does not
    exist -- callers should treat that as "no logs yet" rather than
    an error. Lines are returned in chronological order (oldest
    of the tail first, newest last) so they render naturally in a
    Rich table.
    """
    if n <= 0:
        return []

    target: Path = current_log_file()
    try:
        # Use ``errors="replace"`` so a stray multibyte sequence can
        # never crash the CLI; logger writers are UTF-8 only but
        # rotation / external editors might mess with the file.
        text: str = target.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    except (OSError, PermissionError) as exc:
        _warn_file_logging_disabled(f"could not read {target} ({exc})")
        return []

    lines: list[str] = text.splitlines()
    return lines[-n:]


__all__ = [
    "current_log_file",
    "get_logger",
    "log_dir",
    "tail_log",
]  # fmt: skip
