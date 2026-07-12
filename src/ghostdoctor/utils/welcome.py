"""First-run welcome screen.

When the user runs ``ghostdoctor`` with no subcommand and no config
file has been written yet, we render a one-time welcome panel that
introduces the brand, lists the most useful commands, and points the
user at their first ``check`` run.

After the first invocation the config file exists (because
``config.settings.load_settings`` creates it on demand) so subsequent
bare invocations fall back to the regular banner.

Public entry point: :func:`render_welcome`. Returns ``True`` if the
welcome screen was actually rendered (so the caller knows to skip the
regular banner).
"""

from __future__ import annotations

from ghostdoctor._app_meta import APP_DISPLAY_NAME, APP_NAME, APP_VERSION
from ghostdoctor.config.settings import config_path
from ghostdoctor.utils.console import PANEL_WIDTH
from ghostdoctor.utils.ui import console


def _has_config_file() -> bool:
    """Return True iff the on-disk config file already exists.

    We deliberately don't call ``load_settings`` here -- it would
    *create* the file on first load, defeating the first-run detection.
    """
    try:
        return config_path().exists()
    except OSError:
        # If we can't even stat the path, treat the user as "already
        # past first-run" so we don't show the welcome twice.
        return True


def render_welcome(*, force: bool = False) -> bool:
    """Render the first-run welcome screen if appropriate.

    Returns ``True`` when the welcome was rendered, ``False`` otherwise.
    The caller can use this to decide whether to also render the
    regular :func:`app_banner` afterwards.
    """
    if not force and _has_config_file():
        return False

    body: str = (
        f"[bold]🩺 {APP_DISPLAY_NAME} v{APP_VERSION}[/bold]\n"
        "Lightweight Health Checker for Termux (and every other terminal).\n\n"
        "[bold]Welcome![/bold] This is your first time running GhostDoctor.\n"
        "Here are the most useful commands to get started:\n\n"
        f"  [cyan]{APP_NAME} check[/cyan]      Run all 7 health checks (~3 seconds)\n"
        f"  [cyan]{APP_NAME} report[/cyan]     Write Markdown + JSON health reports\n"
        f"  [cyan]{APP_NAME} fix[/cyan]        Repair detected health issues\n"
        f"  [cyan]{APP_NAME} config[/cyan]     View / reset your config file\n"
        f"  [cyan]{APP_NAME} logs[/cyan]       View the last 20 log entries\n\n"
        f'Run "[cyan]{APP_NAME} check[/cyan]" now to see your first health score.\n\n'
        "[dim]Tip: pass --help to any command for details.[/dim]"
    )

    console.print(f"\n[bold cyan]{APP_DISPLAY_NAME}[/bold cyan] — first run\n")
    from rich.panel import Panel  # local import keeps module top-level clean

    console.print(
        Panel(
            body,
            title=f"[bold cyan]{APP_DISPLAY_NAME}[/bold cyan]",
            border_style="cyan",
            width=PANEL_WIDTH,
            padding=(0, 2),
        )
    )
    return True


__all__ = ["render_welcome"]
