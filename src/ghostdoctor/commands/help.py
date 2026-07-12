"""`ghostdoctor help` command.

Renders a short hint reminding the user that `--help` is available on every
command, and that a bare `ghostdoctor` invocation shows the main banner.
"""

from __future__ import annotations

from ghostdoctor.utils.console import print_info


def run() -> None:
    """Display a short help-styled panel."""
    print_info(
        "Tip: pass [cyan]--help[/cyan] to any command for details,\n"
        'or just run "[cyan]ghostdoctor[/cyan]" for the main banner.'
    )


if __name__ == "__main__":
    run()
