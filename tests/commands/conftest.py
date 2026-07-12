"""Shared fixtures for command-level (CliRunner) tests.

Provides an autouse fixture that re-binds the shared Rich
:data:`ghostdoctor.utils.console.console` (and the re-exported
``utils.ui.console``) to the **current** ``sys.stdout`` before each
test. The shared singleton's ``.file`` is captured at module import
time -- before pytest's stdout-capture fixture swaps it -- so
``CliRunner``-driven tests see an empty ``result.stdout`` unless we
re-anchor it here.

Also mirrors :func:`tests.conftest.isolated_config_dir` locally so
this sub-package is self-contained for fixture discovery.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest


@pytest.fixture
def isolated_config_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Path]:
    """Point the config loader at ``tmp_path`` and yield the resolved file path.

    On Windows the loader reads ``%LOCALAPPDATA%``; on Linux/macOS it
    reads ``$XDG_CONFIG_HOME``. We override whichever the current
    platform uses so the loader never sees the user's real directory.
    """
    if sys.platform == "win32":
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    else:
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    yield tmp_path


@pytest.fixture(autouse=True)
def _rebind_shared_console() -> Iterator[None]:
    """Clear the shared Rich console's ``.file`` so it follows ``sys.stdout``.

    Rich's ``Console`` caches ``sys.stdout`` as its ``.file`` attribute
    at first use. Pytest captures stdout by replacing ``sys.stdout``,
    and :class:`typer.testing.CliRunner` does the same for the
    duration of ``invoke()``. If we left the singleton's ``.file``
    bound to the original stdout, every print would write to that
    stale reference -- so ``result.stdout`` ends up empty while the
    output still leaks into pytest's own capture.

    Setting ``.file = None`` makes Rich re-resolve to the *current*
    ``sys.stdout`` on every print. We do that for both
    :data:`ghostdoctor.utils.console.console` and the re-exported
    ``utils.ui.console`` and restore the previous reference after the
    test so we don't leak state.
    """
    from ghostdoctor.utils import console as _cm
    from ghostdoctor.utils import ui as _ui

    saved_cm_file = _cm.console.file
    saved_ui_file = _ui.console.file
    _cm.console.file = None
    _ui.console.file = None
    try:
        yield
    finally:
        _cm.console.file = saved_cm_file
        _ui.console.file = saved_ui_file
