"""Shared Rich console and styled message helpers.

All terminal output in GhostDoctor goes through this module so styling,
colors, and panel widths stay consistent across every command.

Severity conventions (glyph + colour + title) are owned by
:mod:`utils.ui` -- this module is a thin formatting layer on top of
them so every print_* helper and every panel uses the same convention.
"""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel

# A single Console instance shared by the entire application.
# Using a module-level constant (per the project rules) avoids creating
# multiple Consoles with different widths / colors.
console: Console = Console()

# Visual width of every standard info panel.
PANEL_WIDTH: int = 64


def _panel(title: str, body: str, style: str) -> None:
    """Internal helper: render a titled panel with a colored border."""
    console.print(
        Panel(
            body,
            title=title,
            border_style=style,
            width=PANEL_WIDTH,
            padding=(0, 2),
        )
    )


def _panel_for_severity(severity: str, message: str) -> None:
    """Render a panel whose title and border follow the severity rules.

    This is the single entry point used by all ``print_*`` helpers
    below; it pulls the glyph, colour, and title from the shared
    severity tables in :mod:`utils.ui` so the printed string matches
    the rest of the application.
    """
    from ghostdoctor.utils.ui import severity_color, severity_glyph, severity_title

    color: str = severity_color(severity)
    glyph: str = severity_glyph(severity)
    title_text: str = severity_title(severity)
    _panel(f"{glyph} {title_text}", message, color)


def print_success(message: str) -> None:
    """Render a green success panel (``ok`` severity)."""
    _panel_for_severity("ok", message)


def print_warning(message: str) -> None:
    """Render a yellow warning panel (``warning`` severity)."""
    _panel_for_severity("warning", message)


def print_error(message: str) -> None:
    """Render a red error panel (``critical`` severity).

    Historically, ``print_error`` and ``print_critical`` were separate
    but their visual treatment was the same glyph+red combination --
    they now share a single code path. ``print_critical`` is kept as an
    alias for callers that emphasise the severity level.
    """
    _panel_for_severity("critical", message)


# Kept as a distinct symbol for backwards compatibility: callers that
# want to emphasise "this is critical" can call this directly.
print_critical = print_error


def print_info(message: str) -> None:
    """Render a cyan info panel (neutral, no severity)."""
    _panel("ℹ Info", message, "cyan")


__all__ = [
    "PANEL_WIDTH",
    "console",
    "print_critical",
    "print_error",
    "print_info",
    "print_success",
    "print_warning",
]
