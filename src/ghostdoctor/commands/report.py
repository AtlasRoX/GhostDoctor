"""`ghostdoctor report` command.

Delegates the heavy lifting to ``reports.generator.generate_reports``
and renders a small Rich summary describing what was written. No
business logic lives here -- the generator already collects every
check and computes the score.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ghostdoctor.reports.generator import ReportResult, generate_reports
from ghostdoctor.utils.console import console as _shared_console
from ghostdoctor.utils.ui import (
    blank_line,
    header,
    section,
    summary_footer,
)

# Reuse the project-wide console so output stays in one stream.
_console: Console = _shared_console


def _render_file_row(label: str, result: dict[str, str]) -> None:
    """Render one row in the report-summary table."""
    status: str = result["status"]
    if status == "written":
        glyph: str = "[green]✓[/green]"
        shown_status: str = "[green]written[/green]"
    else:
        glyph = "[red]✖[/red]"
        shown_status = "[red]failed[/red]"
    path: str = result["path"]
    err: str = result["error"]
    _console.print(f"  {glyph} [bold]{label}[/bold]")
    _console.print(f"      [dim]path:[/dim]  {path}")
    _console.print(f"      [dim]status:[/dim] {shown_status}")
    if err:
        _console.print(f"      [red]error:[/red] {err}")


def _render_summary(result: ReportResult, elapsed: float) -> None:
    """Render the small post-write summary panel."""
    section("Report Summary")

    overall: str = result["overall_status"]
    if overall == "ok":
        overall_color: str = "green"
        overall_label: str = "Both files written successfully."
    elif overall == "partial":
        overall_color = "yellow"
        overall_label = "One file failed -- partial report."
    else:
        overall_color = "red"
        overall_label = "Both files failed -- no report generated."

    table: Table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("label", style="cyan", no_wrap=True)
    table.add_column("value", overflow="fold")
    table.add_row("Target directory", result["target_dir"])
    table.add_row("Generated at", result["generated_at"])
    table.add_row(
        "Overall status",
        f"[{overall_color}]{overall}[/{overall_color}]  ({overall_label})",
    )
    _console.print(Panel(table, border_style="cyan", padding=(0, 2)))

    blank_line()
    _console.print("[bold]Files[/bold]")
    _render_file_row("Markdown", result["markdown"])
    _render_file_row("JSON", result["json"])

    blank_line()
    summary_footer(elapsed)


def run(
    target_dir: Optional[Path] = typer.Option(  # noqa: B008
        None,
        "--output",
        "-o",
        help="Directory to write the reports into (defaults to the current directory).",
        file_okay=False,
        dir_okay=True,
        resolve_path=True,
    ),
) -> None:
    """Generate Markdown + JSON health reports.

    Defaults to writing into the current working directory.
    """
    # Section header so the user knows what's running. The main callback
    # already rendered the application banner before we got here.
    header("Report Generator", subtitle="Collecting checks and writing files...")

    # Delegate everything (collection + scoring + file writes).
    started: float = time.perf_counter()
    result: ReportResult = generate_reports(target_dir)
    elapsed: float = time.perf_counter() - started

    # Surface the result.
    _render_summary(result, elapsed)


if __name__ == "__main__":
    run()
