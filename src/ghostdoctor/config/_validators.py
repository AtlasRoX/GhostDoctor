"""Pure coercion helpers for the runtime settings schema.

Every function in this module accepts an arbitrary JSON-decoded value
and returns either:

* the validated, type-coerced value, **or**
* ``fallback`` (the default) when the input is structurally invalid.

When a coercion fails we also append a one-line human description of
the failure to ``errors`` so callers can surface it in the recovery
path. The validators are deliberately tiny and side-effect free: they
do not touch the file system and never raise.

This isolation makes the rules easy to unit-test and impossible to
accidentally regress when adding new fields.
"""

from __future__ import annotations

from typing import Any, Final


def _coerce_bool(
    raw: Any,
    field: str,
    fallback: bool,
    errors: list[str],
) -> bool:
    """Accept real booleans only.

    JSON has a single canonical ``true`` / ``false`` spelling, so we
    refuse to coerce 0 / 1 / "yes" -- the user's intent is ambiguous
    and falling back to the default is the safer choice.
    """
    if isinstance(raw, bool):
        return raw
    errors.append(
        f"{field}: expected boolean, got {type(raw).__name__}; using default."
    )
    return fallback


def _coerce_int(
    raw: Any,
    field: str,
    *,
    fallback: int,
    lo: int,
    hi: int,
    errors: list[str],
) -> int:
    """Accept an int (or an integral float) inside ``[lo, hi]``.

    Booleans are rejected (they subclass ``int`` in Python); we don't
    want ``true`` to silently become ``1`` for a timeout field.
    """
    value: int | None = None
    if isinstance(raw, bool):
        value = None
    elif isinstance(raw, int):
        value = raw
    elif isinstance(raw, float) and raw.is_integer():
        value = int(raw)
    if value is None or not (lo <= value <= hi):
        errors.append(
            f"{field}: expected int in [{lo}, {hi}], got {raw!r}; using default."
        )
        return fallback
    return value


def _coerce_enum(
    raw: Any,
    field: str,
    *,
    fallback: str,
    choices: set[str],
    errors: list[str],
) -> str:
    """Accept a string that is one of ``choices``.

    Case-sensitive -- the user wrote the value intentionally; we
    should not silently rewrite it.
    """
    if isinstance(raw, str) and raw in choices:
        return raw
    errors.append(
        f"{field}: expected one of {sorted(choices)}, got {raw!r}; using default."
    )
    return fallback


# Allowed value for the ``report_format`` field. Re-exported here so
# ``settings.py`` and any future tests import from one place.
REPORT_FORMATS: Final[frozenset[str]] = frozenset({"markdown", "json", "both"})

# Range for the ``timeout_seconds`` field. 1s minimum (anything lower
# is a footgun); 10 minutes maximum (longer than any reasonable CLI
# probe should need).
_TIMEOUT_MIN_S: Final[int] = 1
_TIMEOUT_MAX_S: Final[int] = 600


def validate_field(
    field: str,
    raw: Any,
    defaults: dict[str, Any],
    errors: list[str],
) -> Any:
    """Dispatch the right coercion helper for ``field``.

    Centralising the schema lets callers (and tests) iterate without
    a giant ``if/elif`` chain.
    """
    if field == "show_banner":
        return _coerce_bool(raw, field, defaults[field], errors)
    if field == "color_output":
        return _coerce_bool(raw, field, defaults[field], errors)
    if field == "timeout_seconds":
        return _coerce_int(
            raw,
            field,
            fallback=defaults[field],
            lo=_TIMEOUT_MIN_S,
            hi=_TIMEOUT_MAX_S,
            errors=errors,
        )
    if field == "report_format":
        return _coerce_enum(
            raw,
            field,
            fallback=defaults[field],
            choices=set(REPORT_FORMATS),
            errors=errors,
        )
    if field == "auto_check_updates":
        return _coerce_bool(raw, field, defaults[field], errors)
    # Unknown field -- we keep it as-is and warn so the schema can grow
    # gracefully without crashing older configs.
    errors.append(f"{field}: unknown field; kept as-is.")
    return raw


__all__ = [
    "REPORT_FORMATS",
    "validate_field",
]  # fmt: skip
