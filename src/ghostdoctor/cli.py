"""GhostDoctor entry point.

This file does two things and nothing else:
  1. Build the top-level Typer application.
  2. Register the command modules that live under `commands/`.
"""

from __future__ import annotations

import sys

import typer

from ghostdoctor.commands import check, config, doctor, fix, help, logs, report, version
from ghostdoctor._app_meta import APP_DESCRIPTION, APP_NAME, APP_VERSION
from ghostdoctor.utils.logger import get_logger
from ghostdoctor.utils.ui import app_banner
from ghostdoctor.utils.welcome import render_welcome

app: typer.Typer = typer.Typer(
    name=APP_NAME,
    help=APP_DESCRIPTION,
    add_completion=False,
    no_args_is_help=True,
    rich_markup_mode="rich",
)


# Register every command. Each module exposes a `run()` function that
# the Typer decorator binds to a subcommand.
app.command(name="check", help="Run all system health checks.")(check.run)
app.command(name="fix", help="Attempt to repair detected health issues.")(fix.run)
app.command(name="report", help="Generate a health report from the last check run.")(
    report.run
)
app.command(name="doctor", help="Run a full diagnostic session (check + report).")(
    doctor.run
)
app.command(name="version", help="Print the GhostDoctor version and exit.")(version.run)
app.command(name="help", help="Show help information for GhostDoctor.")(help.run)
app.command(name="logs", help="View GhostDoctor application logs.")(logs.run)

# The `config` command is itself a Typer sub-app with its own
# subcommands (show / reset / path), so it is mounted via add_typer
# instead of the flat ``command`` decorator used above.
app.add_typer(
    config.config_app, name="config", help="Manage GhostDoctor configuration."
)


# --version shortcut that exits before loading anything else.
def _version_callback(value: bool) -> None:
    if value:
        from ghostdoctor._app_meta import APP_DISPLAY_NAME, APP_VERSION

        typer.echo(f"{APP_DISPLAY_NAME} v{APP_VERSION}")
        raise typer.Exit(code=0)


@app.callback()
def main_callback(
    ctx: typer.Context,
    version_flag: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Print the version and exit.",
    ),
) -> None:
    """Show the GhostDoctor banner before any subcommand output.

    The ``check`` command renders its own header so we skip the banner
    there to avoid printing it twice. When the user runs the bare
    ``ghostdoctor`` command (no subcommand) we show the first-run
    welcome screen on a fresh install and the regular banner on every
    subsequent run.
    """
    # Emit a structured startup log line as early as possible so every
    # subcommand invocation is traceable. Failures inside
    # ``get_logger()`` are absorbed there (NullHandler fallback) so we
    # never block the CLI on logging.
    get_logger().info(
        "startup version=%s argv=%s",
        APP_VERSION,
        sys.argv,
    )

    if ctx.invoked_subcommand is None:
        # Bare ``ghostdoctor`` invocation -- show welcome on first run,
        # otherwise show the regular banner.
        if not render_welcome():
            app_banner()
        return

    if ctx.invoked_subcommand != "check":
        app_banner()


if __name__ == "__main__":
    app()
