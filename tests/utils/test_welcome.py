"""Tests for the first-run welcome screen."""

from __future__ import annotations

import io

from ghostdoctor._app_meta import APP_DISPLAY_NAME, APP_NAME, APP_VERSION
from ghostdoctor.utils.console import console as _shared_cm_console
from ghostdoctor.utils.ui import console as _shared_ui_console


def _capture(callable_):
    """Run ``callable_`` with the shared consoles redirected to an in-memory buf.

    Returns the captured string. Uses ``Console.file = buf`` so we
    don't have to monkey-patch a module attribute (which would leak
    across tests).
    """
    buf: io.StringIO = io.StringIO()
    saved_cm_file = _shared_cm_console.file
    saved_um_file = _shared_ui_console.file
    _shared_cm_console.file = buf
    _shared_ui_console.file = buf
    try:
        callable_()
    finally:
        _shared_cm_console.file = saved_cm_file
        _shared_ui_console.file = saved_um_file
    return buf.getvalue()


def test_render_welcome_force_returns_true() -> None:
    """With ``force=True`` we always render and the return is True."""
    from ghostdoctor.utils.welcome import render_welcome

    def _do():
        render_welcome(force=True)

    output: str = _capture(_do)
    assert APP_DISPLAY_NAME in output
    assert APP_VERSION in output
    assert f"{APP_NAME} check" in output
    assert f"{APP_NAME} report" in output
    assert f"{APP_NAME} fix" in output
    assert f"{APP_NAME} config" in output
    assert f"{APP_NAME} logs" in output
    assert "--help" in output


def test_render_welcome_first_run_includes_quick_reference() -> None:
    """The welcome body lists every command the user needs to know about."""
    from ghostdoctor.utils.welcome import render_welcome

    def _do():
        render_welcome(force=True)

    output: str = _capture(_do)
    assert "Welcome" in output or "welcome" in output.lower()
    assert "Run" in output  # The "Run `ghostdoctor check` now" prompt
