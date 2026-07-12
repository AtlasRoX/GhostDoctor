"""Shared pytest fixtures for the GhostDoctor test suite.

Every fixture here is designed to keep tests hermetic — they never
touch the user's real ``~/.config`` or ``~/.cache``. Tests that need
filesystem or env-var isolation should depend on these fixtures
instead of doing their own monkeypatching.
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
