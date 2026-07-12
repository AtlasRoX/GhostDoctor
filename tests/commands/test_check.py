"""End-to-end tests for ``ghostdoctor check``.

These tests drive the Typer application through ``typer.testing.CliRunner``
to verify flag handling, output shape, and the ``--quick`` / ``--full``
scan-mode wiring introduced in Part 22.
"""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from ghostdoctor.cli import app


@pytest.fixture
def runner() -> CliRunner:
    """A fresh CliRunner per test."""
    return CliRunner()


def test_check_default_is_full(runner: CliRunner) -> None:
    """``ghostdoctor check`` (no flags) renders all 7 sections.

    Default mode is ``--full``; the output must mention every section
    title in the documented order.
    """
    result = runner.invoke(app, ["check"])

    assert result.exit_code == 0, result.stdout
    for title in (
        "System Information",
        "Storage Health",
        "Network Health",
        "Package Manager",
        "Python Environment",
        "Node.js Environment",
        "Git Environment",
    ):
        assert title in result.stdout, f"missing section: {title}"


def test_check_quick_skips_network_and_packages(
    runner: CliRunner,
) -> None:
    """``--quick`` omits the two remote-touching sections entirely.

    The Network and Packages section headers must NOT appear in the
    output -- they were not measured.
    """
    result = runner.invoke(app, ["check", "--quick"])

    assert result.exit_code == 0, result.stdout
    assert "Network Health" not in result.stdout
    assert "Package Manager" not in result.stdout
    # The five local sections still render.
    for title in (
        "System Information",
        "Storage Health",
        "Python Environment",
        "Node.js Environment",
        "Git Environment",
    ):
        assert title in result.stdout, f"missing section: {title}"


def test_check_quick_exits_clean_with_json(runner: CliRunner) -> None:
    """``--quick --json`` produces a JSON payload with skipped markers.

    Network + Packages are present in the payload (so consumers see a
    stable shape) but each carries ``"skipped": true`` to distinguish
    "I didn't measure this" from "this is bad".
    """
    result = runner.invoke(app, ["check", "--quick", "--json"])

    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert "network" in payload
    assert "packages" in payload
    assert payload["network"].get("skipped") is True
    assert payload["packages"].get("skipped") is True


def test_check_quick_and_full_raises_bad_parameter(runner: CliRunner) -> None:
    """Passing both ``--quick`` and ``--full`` is rejected with a clear error.

    Typer translates the raised ``BadParameter`` into a non-zero exit
    code and Click writes the conflict message via its Rich error
    formatter. The captured ``output`` combines stdout + stderr so we
    assert against it (Click routes validation errors to stderr).
    """
    result = runner.invoke(app, ["check", "--quick", "--full"])

    assert result.exit_code != 0
    assert "Cannot pass both --quick and --full" in result.output
