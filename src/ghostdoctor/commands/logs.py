"""`ghostdoctor logs` command.

Renders three pieces of information:

1. The directory where log files live.
2. The path of the current (today's) log file.
3. The last 20 lines of that file as a Rich table (timestamp | level
   | message).

Reads go through :func:`utils.logger.tail_log`; nothing in this
module writes to the filesystem.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from rich.table import Table

from ghostdoctor.utils.console import console, print_info
from ghostdoctor.utils.logger import current_log_file, log_dir, tail_log
from ghostdoctor.utils.ui import blank_line, section


# How many recent lines to show. Matches the spec ("Last 20 log entries").
_TAIL_LINES: int = 20

# Matches the format emitted by utils.logger._LOG_FORMAT:
#   "2026-07-11 23:24:01 INFO     ghostdoctor.startup ..."
# The level column is padded to 8 chars by ``%(levelname)-8s`` so we
# tolerate ``INFO   ``, ``WARNING``, etc.
_LOG_LINE_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})\s+"
    r"(?P<time>\d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>[A-Z]+)\s+"
    r"(?P<message>.*)$"
)


class _ParsedLine(NamedTuple):
    """One parsed log entry."""

    timestamp: str
    level: str
    message: str


def _parse_line(raw: str) -> _ParsedLine:
    """Parse one log line.

    Tolerant of malformed lines (rotation truncation, external edits)
    -- those are rendered with the raw text in the message column.
    """
    match = _LOG_LINE_RE.match(raw)
    if match is None:
        return _ParsedLine(timestamp="", level="?", message=raw)
    return _ParsedLine(
        timestamp=f"{match['date']} {match['time']}",
        level=match["level"].strip(),
        message=match["message"],
    )


_LEVEL_COLOR: dict[str, str] = {
    "DEBUG": "dim",
    "INFO": "cyan",
    "WARNING": "yellow",
    "ERROR": "red",
    "CRITICAL": "bold red",
}


def _render_table(entries: list[_ParsedLine]) -> None:
    """Print the parsed entries as a Rich table."""
    table: Table = Table(show_header=True, box=None, padding=(0, 1))
    table.add_column("Time", style="dim", no_wrap=True)
    table.add_column("Level", no_wrap=True)
    table.add_column("Message", overflow="fold")

    for entry in entries:
        color: str = _LEVEL_COLOR.get(entry.level, "")
        level_cell: str = f"[{color}]{entry.level}[/{color}]" if color else entry.level
        table.add_row(entry.timestamp, level_cell, entry.message)

    console.print(table)


def run() -> None:
    """Display the log directory, current file and last 20 entries."""
    section("Application Logs")

    directory: str = str(log_dir())
    active: str = str(current_log_file())
    print_info(
        f"Log directory: [cyan]{directory}[/cyan]\nCurrent file:  [cyan]{active}[/cyan]"
    )
    blank_line()

    lines: list[str] = tail_log(_TAIL_LINES)
    if not lines:
        print_info(
            "No log entries yet — run any subcommand (e.g. "
            "`ghostdoctor check`) to start logging."
        )
        return

    parsed: list[_ParsedLine] = [_parse_line(line) for line in lines]

    section(f"Last {len(parsed)} Entries")
    _render_table(parsed)


if __name__ == "__main__":
    run()
