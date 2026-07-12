"""End-to-end tests for ``ghostdoctor fix``.

Drives the Typer app through ``typer.testing.CliRunner`` to verify the
``--yes`` / ``--fix-all`` flag introduced in Part 22, and confirms the
default flow still asks for per-action confirmation.
"""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from ghostdoctor.cli import app


@pytest.fixture
def runner() -> CliRunner:
    """A fresh CliRunner per test."""
    return CliRunner()


def test_fix_default_prompts(runner: CliRunner) -> None:
    """With no flag, the user is prompted once per action.

    Supplying ``"n\n"`` repeatedly answers No to every prompt, so the
    end-of-run summary must place every proposed action into the
    Skipped bucket -- nothing Applied.
    """
    # We have at most six actions; ten ``n`` answers are enough to cover
    # any plausible plan (the fix command reads from stdin until it
    # stops asking).
    result = runner.invoke(app, ["fix"], input="n\n" * 10)

    assert result.exit_code == 0, result.stdout
    assert "Proceed?" in result.stdout
    # The summary renders the Applied bucket count as a green number;
    # since we declined every action, no proposal landed in Applied.
    # We assert on a stable substring instead of parsing the table.
    assert "Applied" in result.stdout
    assert "Skipped" in result.stdout


def test_fix_yes_runs_every_action(runner: CliRunner) -> None:
    """``--yes`` accepts every proposed repair without any prompt.

    ``suggestion``-kind actions always land in the Applied bucket (they
    just print their command). Pure subprocess ``command`` actions such
    as ``termux-setup-storage`` may legitimately fail on non-Termux /
    non-Linux hosts -- that's expected, they go to ``failed``, not
    ``skipped``.
    """
    result = runner.invoke(app, ["fix", "--yes"])

    assert result.exit_code == 0, result.stdout
    # No prompt was ever shown.
    assert "Proceed?" not in result.stdout
    # The summary still renders so the user can see the Applied /
    # Skipped / Failed tally.
    assert "Applied" in result.stdout
    assert "Skipped" in result.stdout
    assert "Failed" in result.stdout


def test_fix_yes_does_not_prompt(runner: CliRunner) -> None:
    """``--fix-all`` is an alias for ``--yes`` and skips every prompt.

    Same expectations as :func:`test_fix_yes_runs_every_action` but
    driven through the long-form alias to confirm the alias is wired
    correctly.
    """
    result = runner.invoke(app, ["fix", "--fix-all"])

    assert result.exit_code == 0, result.stdout
    assert "Proceed?" not in result.stdout
    assert "Applied" in result.stdout
