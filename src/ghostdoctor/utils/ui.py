"""Reusable UI helpers for the GhostDoctor CLI.

Every visual primitive the command layer needs lives here: section
headers, horizontal rules, the progress spinner with per-section
status, severity-to-color/glyph/title mapping, warning-strip dispatch,
the final summary block, and the compact summary card used by
``check``. The goal is to keep ``commands/check.py`` small and to make
every screen look the same regardless of which command is being run.

This module deliberately contains **no business logic** -- it only
formats already-collected data.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Callable, Generator, Iterable

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.status import Status
from rich.table import Table

if TYPE_CHECKING:
    from ghostdoctor.utils.health_score import HealthScore

# Reuse the project-wide console so all output lands in the same place.
from ghostdoctor.utils.console import PANEL_WIDTH, console as _shared_console

# Shared console alias so callers can ``from utils.ui import console``.
console: Console = _shared_console

# ---------------------------------------------------------------------------
# Severity — the single source of truth.
#
# Every command, panel, table cell, and warning strip routes its
# severity through these constants so the user sees one consistent
# convention everywhere:
#
#     ok        → ✔  / green   / "OK"
#     warning   → ⚠  / yellow   / "Warning"
#     critical  → ✖  / bold red / "Critical"
#     unknown   → ?  / dim      / "Unknown"
# ---------------------------------------------------------------------------

SEVERITY_OK: str = "ok"
SEVERITY_WARNING: str = "warning"
SEVERITY_CRITICAL: str = "critical"
SEVERITY_UNKNOWN: str = "unknown"

SEVERITY_COLOR: dict[str, str] = {
    SEVERITY_OK: "green",
    SEVERITY_WARNING: "yellow",
    SEVERITY_CRITICAL: "bold red",
    SEVERITY_UNKNOWN: "dim",
}

SEVERITY_GLYPH: dict[str, str] = {
    SEVERITY_OK: "✔",
    SEVERITY_WARNING: "⚠",
    SEVERITY_CRITICAL: "✖",
    SEVERITY_UNKNOWN: "?",
}

# Capitalised title text used in panel headers and warning strips.
SEVERITY_TITLE: dict[str, str] = {
    SEVERITY_OK: "OK",
    SEVERITY_WARNING: "Warning",
    SEVERITY_CRITICAL: "Critical",
    SEVERITY_UNKNOWN: "Unknown",
}


# ---------------------------------------------------------------------------
# Severity helpers.
# ---------------------------------------------------------------------------


def severity_color(severity: str) -> str:
    """Return the Rich colour name for ``severity`` (falls back to dim)."""
    return SEVERITY_COLOR.get(severity, SEVERITY_COLOR[SEVERITY_UNKNOWN])


def severity_glyph(severity: str) -> str:
    """Return the glyph for ``severity`` (falls back to ``?``)."""
    return SEVERITY_GLYPH.get(severity, SEVERITY_GLYPH[SEVERITY_UNKNOWN])


def severity_title(severity: str) -> str:
    """Return the capitalised title for ``severity`` (e.g. ``OK`` / ``Critical``)."""
    return SEVERITY_TITLE.get(severity, SEVERITY_TITLE[SEVERITY_UNKNOWN])


def format_elapsed(seconds: float) -> str:
    """Render an elapsed-second count as ``'1.24s'`` or ``'532ms'``."""
    if seconds < 1.0:
        return f"{int(seconds * 1000)} ms"
    return f"{seconds:.2f}s"


# ---------------------------------------------------------------------------
# Section primitives.
# ---------------------------------------------------------------------------


def header(title: str, *, subtitle: str | None = None) -> None:
    """Render the main application header (title rule + optional subtitle)."""
    console.print(Rule(title, style="cyan", align="left"))
    if subtitle:
        console.print(f"[dim]{subtitle}[/dim]")


def section(title: str) -> None:
    """Render a section divider. Slimmer than ``header``."""
    console.print(Rule(f"[bold]{title}[/bold]", style="cyan", align="left"))


def blank_line() -> None:
    """Print a single blank line. Tiny but called often enough to factor out."""
    console.print()


# ---------------------------------------------------------------------------
# Warning-strip dispatch.
# ---------------------------------------------------------------------------


def emit_warning_strips(
    severity: str,
    warnings: Iterable[str],
) -> None:
    """Render the severity-appropriate panel for each warning message.

    Replaces the repeated ``for msg in report['warnings']: if severity ==
    'critical': ...`` block that used to live in every per-check render
    helper.
    """
    color: str = severity_color(severity)
    glyph: str = severity_glyph(severity)
    title_text: str = severity_title(severity)
    title: str = f"[{color}]{glyph} {title_text}[/{color}]"
    for msg in warnings:
        console.print(Panel(msg, title=title, border_style=color, padding=(0, 2)))


# ---------------------------------------------------------------------------
# Per-section panel + table rendering.
# ---------------------------------------------------------------------------


def render_kv_panel(
    title: str,
    rows: dict[str, str],
    *,
    unknown: str = "Unknown",
    explain_fn: Callable[[str], str | None] | None = None,
) -> None:
    """Render the standard cyan-bordered key/value panel used by every check.

    Centralises the layout so the section header, indicator column,
    label column and value column stay consistent across panels.

    ``explain_fn`` is an optional callable that, given a label, returns
    a one-line "what this means" string. When provided, the explanation
    is rendered below the value in a dim style. Used by
    ``ghostdoctor check --explain``.
    """
    table: Table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("status", no_wrap=True)
    table.add_column("label", style="cyan", no_wrap=True)
    table.add_column("value", overflow="fold")
    for label, value in rows.items():
        is_unknown: bool = value == unknown or not value.strip()
        if is_unknown:
            indicator: str = f"[red]{severity_glyph(SEVERITY_CRITICAL)}[/red]"
        else:
            indicator = f"[green]{severity_glyph(SEVERITY_OK)}[/green]"
        shown: str = value if value else unknown
        if explain_fn is not None:
            note: str | None = explain_fn(label)
            if note:
                shown = f"{shown}\n[dim]{note}[/dim]"
        table.add_row(indicator, label, shown)
    console.print(Panel(table, title=title, border_style="cyan", padding=(0, 2)))


# ---------------------------------------------------------------------------
# Progress runner.
# ---------------------------------------------------------------------------


@contextmanager
def progress_spinner(
    message: str = "Running checks...",
) -> Generator[Status, None, None]:
    """Context manager that yields a Rich ``Status`` spinner.

    Usage::

        with progress_spinner("Running checks...") as status:
            info = collect_system_info()
            status.update("System OK")
            storage = collect_storage_info()
            ...

    The spinner is rendered to the same shared console as everything
    else, so output stays in one stream.
    """
    with console.status(message, spinner="dots") as status:
        yield status


def announce_step(status: Status, name: str, severity: str) -> None:
    """Update the spinner with a coloured ``[✔] Storage`` style message."""
    glyph: str = severity_glyph(severity)
    color: str = severity_color(severity)
    status.update(f"[{color}]{glyph} {name}[/{color}]")


def announce_section(name: str, severity: str) -> None:
    """Print a final per-section status line after the spinner is done.

    Used when the spinner has already been stopped and we want each
    completed check to print its own ✔/⚠/✖ line, matching the spec's
    example flow.
    """
    glyph: str = severity_glyph(severity)
    color: str = severity_color(severity)
    console.print(f"[{color}]{glyph} {name}[/{color}]")


# ---------------------------------------------------------------------------
# Summary primitives.
# ---------------------------------------------------------------------------


def summary_score(score: int, max_score: int, status_label: str) -> None:
    """Render the Health Score summary block (score + status)."""
    if status_label in ("Excellent", "Good"):
        color: str = "green"
    elif status_label == "Fair":
        color = "yellow"
    else:
        color = "red"
    console.print(
        f"[bold {color}]{score} / {max_score}[/bold {color}]    "
        f"[{color}]{status_label}[/{color}]"
    )


def summary_recommendations(recommendations: Iterable[str]) -> None:
    """Render the recommendation list, or a calm "all good" line."""
    recs: list[str] = list(recommendations)
    if not recs:
        console.print("[dim]No recommendations -- everything looks healthy.[/dim]")
        return
    console.print("[bold]Recommendations[/bold]")
    for rec in recs:
        console.print(f"[cyan]•[/cyan] {rec}")


def summary_footer(elapsed_seconds: float) -> None:
    """Render the closing footer line with elapsed time."""
    console.print(
        f"\n[dim]Finished in[/dim] [bold]{format_elapsed(elapsed_seconds)}[/bold]"
    )


# ---------------------------------------------------------------------------
# Compact summary card (used at the top of `check`).
# ---------------------------------------------------------------------------


def summary_card(score: "HealthScore") -> None:  # noqa: F821
    """Render the compact summary card shown at the top of ``check``.

    Layout:
        ┌──────────────────────────────────────────┐
        │  68 / 100    Fair                        │
        │                                          │
        │  Category    Severity                    │
        │  System      ✔                          │
        │  Storage     ✖                          │
        │  ...                                     │
        └──────────────────────────────────────────┘

    ``score`` is a :class:`HealthScore` TypedDict (referenced as a
    string to avoid a circular import with ``utils.health_score``).
    """
    table: Table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("category", style="cyan", no_wrap=True)
    table.add_column("severity", no_wrap=True)
    for cat in score["categories"]:
        if cat.get("skipped", False):
            # Skipped categories don't get a severity glyph -- a dim
            # dash is the universal "not measured" marker.
            table.add_row(cat["name"], "[dim]—[/dim]")
            continue
        sev: str = cat["severity"]
        glyph: str = severity_glyph(sev)
        color: str = severity_color(sev)
        table.add_row(cat["name"], f"[{color}]{glyph}[/{color}]")

    # Score line: same colour rules as summary_score() so a "Poor" red
    # card is consistent with the "Poor" line at the bottom of check.
    status_label: str = score["status"]
    if status_label in ("Excellent", "Good"):
        score_color: str = "green"
    elif status_label == "Fair":
        score_color = "yellow"
    else:
        score_color = "red"
    score_text: str = (
        f"[bold {score_color}]{score['score']} / {score['max_score']}[/bold {score_color}]"
        f"   [{score_color}]{status_label}[/{score_color}]"
    )
    # Build a renderable group so the Table renders inside the Panel
    # (an f-string would call repr on it).
    from rich.console import Group
    from rich.text import Text

    body: Group = Group(Text.from_markup(score_text), Text(""), table)
    console.print(
        Panel(body, title="Health Score", border_style="cyan", padding=(0, 2))
    )


# ---------------------------------------------------------------------------
# Banner (preserves the existing ghostdoctor invocation behaviour).
# ---------------------------------------------------------------------------


def app_banner() -> None:
    """Render the cyan GhostDoctor banner shown for the bare command."""
    from ghostdoctor._app_meta import APP_DISPLAY_NAME, APP_NAME, APP_VERSION

    body: str = (
        "[bold]🩺 GhostDoctor[/bold]\n"
        "Lightweight Health Checker for Termux\n\n"
        f"[dim]Version:[/dim] {APP_VERSION}\n\n"
        f'Run "[cyan]{APP_NAME} check[/cyan]" to start.'
    )
    console.print(
        Panel(
            body,
            title=APP_DISPLAY_NAME,
            border_style="cyan",
            width=PANEL_WIDTH,
            padding=(0, 2),
        )
    )


__all__ = [
    "PANEL_WIDTH",
    "SEVERITY_COLOR",
    "SEVERITY_CRITICAL",
    "SEVERITY_GLYPH",
    "SEVERITY_OK",
    "SEVERITY_TITLE",
    "SEVERITY_UNKNOWN",
    "SEVERITY_WARNING",
    "announce_section",
    "announce_step",
    "app_banner",
    "blank_line",
    "console",
    "emit_warning_strips",
    "format_elapsed",
    "header",
    "progress_spinner",
    "render_kv_panel",
    "section",
    "severity_color",
    "severity_glyph",
    "severity_title",
    "summary_card",
    "summary_footer",
    "summary_recommendations",
    "summary_score",
]  # fmt: skip
