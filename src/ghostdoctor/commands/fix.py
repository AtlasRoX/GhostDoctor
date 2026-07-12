"""`ghostdoctor fix` command.

Thin orchestrator that delegates to ``repair.fixer.run_repair_plan``.
The actual repair logic (plan building, confirmation, execution,
summary) lives in ``repair/`` so health checks and repair actions
stay structurally separate.

Flags
-----
--yes, --fix-all
    Accept every proposed repair without a per-action ``Proceed? (y/N)``
    prompt. The end-of-run summary still shows what was
    Applied / Skipped / Failed.
"""

from __future__ import annotations

import typer

from ghostdoctor.repair import run_repair_plan


def run(
    yes: bool = typer.Option(
        False,
        "--yes",
        "--fix-all",
        help=(
            "Accept every proposed repair without prompting. "
            "The end-of-run summary still records Applied / Skipped / Failed."
        ),
    ),
) -> None:
    """Entry point used by the main Typer app."""
    run_repair_plan(yes=yes)


if __name__ == "__main__":
    run(yes=True)  # pragma: no cover
