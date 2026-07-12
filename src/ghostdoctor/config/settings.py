"""Persistent runtime settings for GhostDoctor.

The settings in this module are *user-configurable*. They live in a
single JSON file under the platform's conventional config directory
and are loaded on demand by ``load_settings()``. The schema, the
defaults, and the persistence rules all live here so future parts
have a single, well-typed entry point.

Failure modes the loader handles gracefully:

* **File missing** -- first launch. Write the defaults and return them.
* **Invalid JSON** -- corrupted file. Write the defaults and return them.
* **Partial / wrong-type fields** -- some keys valid, others not.
  Keep the valid fields, replace the invalid ones with defaults,
  write the merged result back so the next launch is clean.

Nothing in this module talks to the network, the terminal, or any of
the health checks; configuration is intentionally independent of
business logic.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Final, TypedDict

from ghostdoctor.config._validators import validate_field

# ---------------------------------------------------------------------------
# Typed schema.
# ---------------------------------------------------------------------------


class Settings(TypedDict, total=False):
    """The full set of runtime settings.

    ``total=False`` because the loader treats every field as optional
    -- a missing key simply falls back to the default for that field.
    """

    show_banner: bool
    color_output: bool
    timeout_seconds: int
    report_format: str
    auto_check_updates: bool


# Canonical defaults for every field. The order here defines the
# display order in `config show`, so keep the most "frequently
# changed" knobs at the top.
DEFAULTS: Final[dict[str, Any]] = {
    "show_banner": True,
    "color_output": True,
    "timeout_seconds": 30,
    "report_format": "both",
    "auto_check_updates": False,
}

# Human-readable type / range description for each field, shown by
# `ghostdoctor config show`.
FIELD_DESCRIPTIONS: Final[dict[str, str]] = {
    "show_banner": "Print the GhostDoctor banner on launch.",
    "color_output": "Use Rich colors and styling in terminal output.",
    "timeout_seconds": "Default subprocess timeout in seconds (1..600).",
    "report_format": "Format used by `ghostdoctor report` (markdown|json|both).",
    "auto_check_updates": "Check for new GhostDoctor releases on launch.",
}

# Pretty-printed type label for each field, shown in the `show` table.
FIELD_TYPES: Final[dict[str, str]] = {
    "show_banner": "bool",
    "color_output": "bool",
    "timeout_seconds": "int (1..600)",
    "report_format": "enum (markdown|json|both)",
    "auto_check_updates": "bool",
}


# ---------------------------------------------------------------------------
# Path resolution.
# ---------------------------------------------------------------------------


def config_path() -> Path:
    """Return the absolute path of the user's config file.

    On Linux / macOS we honour ``$XDG_CONFIG_HOME`` and fall back to
    ``~/.config/ghostdoctor/config.json`` (the spec's literal path).
    On Windows we use ``%LOCALAPPDATA%\\GhostDoctor\\config.json``,
    which is the conventional Windows location for per-user app
    configuration.
    """
    if sys.platform == "win32":
        base_dir: Path = (
            Path(
                os.environ.get("LOCALAPPDATA")
                or os.environ.get("APPDATA")
                or str(Path.home())
            )
            / "GhostDoctor"
        )
    else:
        base_dir = (
            Path(os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config"))
            / "ghostdoctor"
        )
    return base_dir / "config.json"


# ---------------------------------------------------------------------------
# Read / write.
# ---------------------------------------------------------------------------


def _read_raw(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Read the JSON file at ``path``.

    Returns ``(payload, error)`` where exactly one of them is non-None:

    * ``(dict, None)``  -- the file parsed cleanly to a JSON object.
    * ``(None, msg)``   -- missing / unreadable / corrupt / wrong type.

    The error message is suitable for printing in a recovery panel.
    """
    try:
        text: str = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, f"config file not found at {path}"
    except (OSError, PermissionError) as exc:
        return None, f"could not read config file ({exc})"

    try:
        payload: object = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"config file is not valid JSON ({exc.msg} at line {exc.lineno})"

    if not isinstance(payload, dict):
        return None, "config root must be a JSON object"

    return payload, None


def _validate(
    raw: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Run every value in ``raw`` through the per-field coercion helper.

    Returns ``(clean_settings, errors)``. ``clean_settings`` always
    contains the canonical keys; fields absent from ``raw`` are
    filled with defaults, invalid fields are replaced with their
    default, unknown keys are preserved and surfaced in ``errors``.
    """
    clean: dict[str, Any] = dict(DEFAULTS)
    errors: list[str] = []

    for key in raw:
        if key not in DEFAULTS:
            # Unknown key -- keep it verbatim, surface a warning.
            clean[key] = raw[key]
            errors.append(f"{key}: unknown field; kept as-is.")

    for key, default in DEFAULTS.items():
        if key not in raw:
            # Missing key -- silently use the default.
            continue
        clean[key] = validate_field(key, raw[key], DEFAULTS, errors)

    return clean, errors


def _write_atomic(path: Path, payload: dict[str, Any]) -> str | None:
    """Write ``payload`` to ``path`` as pretty JSON.

    Returns an error message on failure, ``None`` on success. We
    create the parent directory on demand and use ``pathlib`` so the
    code is portable.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        text: str = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=False)
        path.write_text(text + "\n", encoding="utf-8")
    except (OSError, PermissionError, TypeError, ValueError) as exc:
        return f"could not write config file ({exc})"
    return None


def load_settings(*, recover: bool = True) -> tuple[dict[str, Any], list[str]]:
    """Load the user's settings, repairing the file when needed.

    Returns ``(settings, messages)`` where ``messages`` is a list of
    human-readable notes about anything we had to fix on the way in
    (missing file, bad JSON, partial config). When everything is
    clean, ``messages`` is empty.

    When ``recover`` is True (the default) and we encounter any kind
    of failure, we rewrite the file with the cleaned settings so the
    next launch is clean.
    """
    path: Path = config_path()
    messages: list[str] = []

    raw, err = _read_raw(path)
    if raw is None:
        # Missing / unreadable / corrupt -- rewrite defaults.
        messages.append(err or "config file is unusable")
        defaults: dict[str, Any] = dict(DEFAULTS)
        if recover:
            write_err: str | None = _write_atomic(path, defaults)
            if write_err is None:
                messages.append(f"rewrote defaults to {path}")
            else:
                messages.append(write_err)
        return defaults, messages

    clean, validation_errors = _validate(raw)
    messages.extend(validation_errors)

    if validation_errors and recover:
        # Some fields were bad -- persist the cleaned-up version.
        write_err = _write_atomic(path, clean)
        if write_err is None:
            messages.append(f"updated config to repair invalid fields at {path}")
        else:
            messages.append(write_err)

    return clean, messages


def save_settings(settings: dict[str, Any]) -> str | None:
    """Persist ``settings`` to the config file.

    Returns an error message on failure, ``None`` on success. Fields
    not in ``DEFAULTS`` are dropped; missing fields are filled with
    defaults so the file is always complete.
    """
    clean, _ = _validate(settings)
    return _write_atomic(config_path(), clean)


def reset_settings() -> tuple[dict[str, Any], str | None]:
    """Overwrite the config file with the defaults.

    Returns ``(defaults, error_message)``.
    """
    defaults: dict[str, Any] = dict(DEFAULTS)
    err: str | None = _write_atomic(config_path(), defaults)
    return defaults, err


__all__ = [
    "DEFAULTS",
    "FIELD_DESCRIPTIONS",
    "FIELD_TYPES",
    "Settings",
    "config_path",
    "load_settings",
    "reset_settings",
    "save_settings",
]  # fmt: skip
