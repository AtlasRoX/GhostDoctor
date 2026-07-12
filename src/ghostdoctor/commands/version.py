"""`ghostdoctor version` command.

Kept intentionally tiny so a bare `--version` flag never loads the rest of
the application. Metadata is imported from `_app_meta` only.
"""

from __future__ import annotations

import typer

from ghostdoctor._app_meta import APP_DISPLAY_NAME, APP_VERSION


def run() -> None:
    """Print the application name and version."""
    typer.echo(f"{APP_DISPLAY_NAME} v{APP_VERSION}")
    raise typer.Exit(code=0)


if __name__ == "__main__":
    run()
