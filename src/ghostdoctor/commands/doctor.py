"""`ghostdoctor doctor` command placeholder.

The full implementation will combine `check` + `report` for a one-shot run.
"""

from __future__ import annotations

from ghostdoctor.utils.console import print_success


def run() -> None:
    """Entry point used by the main Typer app."""
    print_success(
        "Doctor command is ready.\nFull diagnostics will be implemented in a later part."
    )


if __name__ == "__main__":
    run()
