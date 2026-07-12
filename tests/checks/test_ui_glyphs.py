"""Tests for the centralised severity glyphs/colours/titles.

These are the single source of truth used everywhere in the CLI, so
they have to stay stable -- a typo here would change every panel.
"""

from __future__ import annotations

import io

from ghostdoctor.utils.ui import (
    SEVERITY_COLOR,
    SEVERITY_CRITICAL,
    SEVERITY_GLYPH,
    SEVERITY_OK,
    SEVERITY_TITLE,
    SEVERITY_UNKNOWN,
    SEVERITY_WARNING,
    render_kv_panel,
    severity_color,
    severity_glyph,
    severity_title,
)


def _capture(callable_):
    """Run ``callable_`` with a fresh in-memory Console and return its output.

    Uses a brand-new Console instead of monkey-patching the shared
    singleton in :mod:`ghostdoctor.utils.console`. That way other test
    files (e.g. the CliRunner tests under ``tests/commands/``) keep
    seeing the module-level console as Rich left it.
    """
    buf: io.StringIO = io.StringIO()
    # render_kv_panel takes only the data + an optional explain_fn; the
    # console to print to is the shared singleton. We swap it for the
    # duration of the call, then restore the previous reference so we
    # don't leak state if render_kv_panel ever stops needing the
    # singleton.
    from ghostdoctor.utils import ui as _ui
    from ghostdoctor.utils import console as _cm

    saved_cm_file = _cm.console.file
    saved_um_file = _ui.console.file
    _cm.console.file = buf
    _ui.console.file = buf
    try:
        callable_()
    finally:
        _cm.console.file = saved_cm_file
        _ui.console.file = saved_um_file
    return buf.getvalue()


def test_severity_glyphs_are_stable() -> None:
    """Glyphs are the documented ✔ / ⚠ / ✖ / ? characters."""
    assert SEVERITY_GLYPH[SEVERITY_OK] == "✔"
    assert SEVERITY_GLYPH[SEVERITY_WARNING] == "⚠"
    assert SEVERITY_GLYPH[SEVERITY_CRITICAL] == "✖"
    assert SEVERITY_GLYPH[SEVERITY_UNKNOWN] == "?"


def test_severity_helpers_use_the_dicts() -> None:
    """The helpers return the same values the dicts hold."""
    for sev in (SEVERITY_OK, SEVERITY_WARNING, SEVERITY_CRITICAL, SEVERITY_UNKNOWN):
        assert severity_glyph(sev) == SEVERITY_GLYPH[sev]
        assert severity_color(sev) == SEVERITY_COLOR[sev]
        assert severity_title(sev) == SEVERITY_TITLE[sev]


def test_unknown_severity_falls_back_to_unknown() -> None:
    """Garbage input is treated as 'unknown' instead of raising."""
    assert severity_glyph("garbage") == SEVERITY_GLYPH[SEVERITY_UNKNOWN]
    assert severity_color("garbage") == SEVERITY_COLOR[SEVERITY_UNKNOWN]
    assert severity_title("garbage") == SEVERITY_TITLE[SEVERITY_UNKNOWN]


def test_render_kv_panel_uses_ok_glyph_for_known_values() -> None:
    """A value panel with a known value should use the ✔ glyph."""

    def _do():
        render_kv_panel(
            "Section",
            {"Field": "Value"},
            unknown="Unknown",
        )

    out: str = _capture(_do)
    assert "✔" in out
    assert "Field" in out
    assert "Value" in out


def test_render_kv_panel_uses_critical_glyph_for_unknown() -> None:
    """A value panel with an Unknown value should use the ✖ glyph."""

    def _do():
        render_kv_panel(
            "Section",
            {"Field": "Unknown"},
            unknown="Unknown",
        )

    out: str = _capture(_do)
    assert "✖" in out


def test_render_kv_panel_uses_explain_fn_when_provided() -> None:
    """An explain_fn callback renders the note under the value."""

    def _explainer(label: str) -> str | None:
        return "this is what it means"

    def _do():
        render_kv_panel(
            "Section",
            {"Field": "Value"},
            unknown="Unknown",
            explain_fn=_explainer,
        )

    out: str = _capture(_do)
    assert "this is what it means" in out
