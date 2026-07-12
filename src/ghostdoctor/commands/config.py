"""`ghostdoctor config` subcommand group.

Three subcommands:

* ``ghostdoctor config show``   -- render the live settings as a Rich table.
* ``ghostdoctor config reset``  -- overwrite the config file with defaults.
* ``ghostdoctor config path``   -- print the absolute path of the config file.

All persistence lives in :mod:`config.settings`; this module only
formats results for the terminal.
"""

from __future__ import annotations

import json

import typer
from rich.table import Table

from ghostdoctor._app_meta import APP_NAME
from ghostdoctor.config.settings import (
    DEFAULTS,
    FIELD_DESCRIPTIONS,
    FIELD_TYPES,
    config_path,
    load_settings,
    reset_settings,
)
from ghostdoctor.utils.console import (
    console,
    print_error,
    print_info,
    print_success,
    print_warning,
)
from ghostdoctor.utils.ui import blank_line, section

config_app: typer.Typer = typer.Typer(
    name="config",
    help="Manage GhostDoctor configuration.",
    add_completion=False,
    no_args_is_help=True,
    rich_markup_mode="rich",
)


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------


def _format_value(key: str, value: object) -> str:
    """Render a field value consistently for the show table."""
    if key == "report_format":
        return f"[cyan]{value}[/cyan]"
    if key == "timeout_seconds":
        return f"[cyan]{value}[/cyan] s"
    if isinstance(value, bool):
        return "[green]true[/green]" if value else "[red]false[/red]"
    return str(value)


def _render_show_table(
    current: dict[str, object],
    defaults: dict[str, object],
) -> None:
    """Print the multi-column Rich table for `ghostdoctor config show`."""
    table: Table = Table(show_header=True, box=None, padding=(0, 1))
    table.add_column("Setting", style="cyan", no_wrap=True)
    table.add_column("Current", no_wrap=True)
    table.add_column("Default", no_wrap=True)
    table.add_column("Type", style="dim", no_wrap=True)
    table.add_column("Description", overflow="fold")

    for key in DEFAULTS:
        table.add_row(
            key,
            _format_value(key, current.get(key, DEFAULTS[key])),
            _format_value(key, defaults.get(key, "")),
            FIELD_TYPES.get(key, ""),
            FIELD_DESCRIPTIONS.get(key, ""),
        )

    console.print(table)


def _recovery_notes(notes: list[str]) -> None:
    """Surface recovery warnings collected during `load_settings`."""
    if not notes:
        return
    print_warning(
        "Recovered from one or more configuration issues:\n"
        + "\n".join(f"• {note}" for note in notes)
    )
    blank_line()


# ---------------------------------------------------------------------------
# Subcommands.
# ---------------------------------------------------------------------------


@config_app.command("show")
def show() -> None:
    """Display the current configuration and its defaults."""
    section("Current Configuration")
    settings, notes = load_settings()
    _recovery_notes(notes)
    _render_show_table(settings, DEFAULTS)
    blank_line()
    location: str = str(config_path())
    print_info(
        f"Config file: [cyan]{location}[/cyan]\n"
        f'Run "[cyan]{APP_NAME} config path[/cyan]" to copy the exact path.'
    )


@config_app.command("reset")
def reset() -> None:
    """Reset the configuration to defaults (overwrites the file)."""
    section("Reset Configuration")
    location = config_path()
    print_warning(
        f"This will overwrite your config file at [cyan]{location}[/cyan] "
        "with default values."
    )
    defaults, err = reset_settings()
    if err is not None:
        print_error(f"Could not reset configuration: {err}")
        raise typer.Exit(code=2)
    print_success("Configuration reset to defaults.")
    blank_line()
    # Echo the new file so the user can confirm.
    raw: str = json.dumps(defaults, indent=2, ensure_ascii=False)
    console.print(f"[dim]New contents of {location}:[/dim]")
    console.print(raw)


@config_app.command("path")
def show_path() -> None:
    """Print the absolute path of the configuration file."""
    print_info(str(config_path()))


if __name__ == "__main__":
    # Allow `python -m commands.config show` for debugging.
    config_app()
