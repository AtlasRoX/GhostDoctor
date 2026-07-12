"""Capture deterministic snapshots of every GhostDoctor command.

Run with ``PHASE=before`` (or ``after``) to write text files into
``docs/snapshots/<phase>/<command>.txt``.

Why a script instead of running the CLI live: Rich honours the live
terminal width and colour system, which makes raw stdout noisy and
unstable across machines. We replace the shared console with a
deterministic ``Console(width=120, color_system=None, force_terminal=False)``
so the captured text is the same everywhere.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

# Force UTF-8 so the 🩺 emoji doesn't blow up on Windows.
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

# Snapshot parameters -- must match the call site below.
SNAPSHOT_WIDTH: int = 120


def _install_recording_console() -> io.StringIO:
    """Replace the shared console with a deterministic recording one.

    Two module-level bindings need updating:
    * ``ghostdoctor.utils.console.console`` (the source of truth)
    * ``ghostdoctor.utils.ui.console`` (a re-export that was bound at
      module import time, so a swap on the source doesn't propagate).
    """
    from rich.console import Console

    from ghostdoctor.utils import console as console_module
    from ghostdoctor.utils import ui as ui_module

    captured: io.StringIO = io.StringIO()
    recording = Console(
        file=captured,
        width=SNAPSHOT_WIDTH,
        color_system=None,
        force_terminal=False,
        record=False,
        legacy_windows=False,
    )
    console_module.console = recording  # type: ignore[attr-defined]
    ui_module.console = recording  # type: ignore[attr-defined]
    return captured


def _write_snapshot(name: str, phase: str, body: str) -> Path:
    out_dir: Path = Path(__file__).parent.parent / phase
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path: Path = out_dir / f"{name}.txt"
    out_path.write_text(body, encoding="utf-8")
    return out_path


def _capture(name: str, phase: str, fn) -> None:
    """Run ``fn(phase)`` with a fresh recording console and write its output."""
    import typer

    captured: io.StringIO = _install_recording_console()
    try:
        try:
            fn(phase)
        except typer.Exit:
            # Commands like `version` exit after printing. That's fine.
            pass
        except SystemExit:
            pass
    finally:
        text: str = captured.getvalue()
        out: Path = _write_snapshot(name, phase, text)
        print(f"  wrote {out.relative_to(Path.cwd())} ({len(text)} bytes)")


# -- Per-command capture functions -----------------------------------------


def cap_bare(phase: str) -> None:
    """Bare `ghostdoctor` invocation (no subcommand)."""
    from ghostdoctor._app_meta import APP_DISPLAY_NAME, APP_NAME, APP_VERSION
    from ghostdoctor.utils.console import console as _c
    from ghostdoctor.utils.ui import app_banner

    rendered_welcome: bool = False
    try:
        from ghostdoctor.utils.welcome import render_welcome

        rendered_welcome = render_welcome(force=(phase == "before"))
    except ImportError:
        # The welcome module doesn't exist yet (before-state capture).
        pass

    if not rendered_welcome:
        app_banner()
    _c.print(f"[dim]{APP_NAME} v{APP_VERSION}[/dim]")
    _ = APP_DISPLAY_NAME  # keep the import; used by the panel title.


def cap_version(_phase: str) -> None:
    # The actual `version` command calls typer.echo (which bypasses
    # Rich) and then raises typer.Exit(0). We print the exact same
    # string into the shared Rich console so it ends up in the buffer.
    from ghostdoctor._app_meta import APP_DISPLAY_NAME, APP_VERSION

    from ghostdoctor.utils.console import console as _shared_console

    _shared_console.print(f"{APP_DISPLAY_NAME} v{APP_VERSION}")


def cap_help(_phase: str) -> None:
    from ghostdoctor.commands.help import run

    run()


def cap_doctor(_phase: str) -> None:
    from ghostdoctor.commands.doctor import run

    run()


def cap_check(_phase: str, *, explain: bool = False, as_json: bool = False) -> None:
    import io as _io
    import sys as _sys

    import typer

    from ghostdoctor.commands.check import run

    # The --json path uses sys.stdout.write(...) which bypasses Rich.
    # Capture the real stdout too and re-play it through the Rich
    # console so the snapshot ends up with the same text the user sees.
    saved_stdout = _sys.stdout
    stdout_buf: _io.StringIO = _io.StringIO()
    _sys.stdout = stdout_buf

    try:
        run(json_output=as_json, explain=explain)
    except typer.Exit:
        pass
    except SystemExit:
        pass
    finally:
        _sys.stdout = saved_stdout

    if stdout_buf.tell() > 0:
        from ghostdoctor.utils.console import console as _shared_console

        _shared_console.print(stdout_buf.getvalue().rstrip("\n"))


def cap_report(phase: str) -> None:
    # `report` writes two files; capture the CLI's stdout output via a
    # direct call to run() with sys.argv tweaked.
    from ghostdoctor.commands.report import run as report_run

    original_argv: list[str] = sys.argv
    sys.argv = [
        "ghostdoctor",
        "report",
        "--output",
        str(Path(__file__).parent / f"_tmp_{phase}"),
    ]
    try:
        report_run(target_dir=Path(__file__).parent / f"_tmp_{phase}")
    except SystemExit:
        pass
    finally:
        sys.argv = original_argv


def cap_config_show(_phase: str) -> None:
    import sys as _sys

    import typer

    from ghostdoctor.commands import config as config_module

    test_app = typer.Typer()
    test_app.add_typer(config_module.config_app, name="config")
    saved_argv = _sys.argv
    _sys.argv = ["ghostdoctor", "config", "show"]
    try:
        test_app(standalone_mode=False)
    except SystemExit:
        pass
    finally:
        _sys.argv = saved_argv


def cap_config_path(_phase: str) -> None:
    import sys as _sys

    import typer

    from ghostdoctor.commands import config as config_module

    test_app = typer.Typer()
    test_app.add_typer(config_module.config_app, name="config")
    saved_argv = _sys.argv
    _sys.argv = ["ghostdoctor", "config", "path"]
    try:
        test_app(standalone_mode=False)
    except SystemExit:
        pass
    finally:
        _sys.argv = saved_argv


def cap_logs(_phase: str) -> None:
    from ghostdoctor.commands.logs import run

    run()


# -- Entry point ------------------------------------------------------------


def main() -> int:
    phase: str = os.environ.get("PHASE", "before")
    if phase not in ("before", "after"):
        print(f"Unknown phase: {phase}", file=sys.stderr)
        return 2

    print(f"Capturing '{phase}' snapshots into docs/snapshots/{phase}/ ...")

    _capture("version", phase, cap_version)
    _capture("bare", phase, cap_bare)
    _capture("help", phase, cap_help)
    _capture("doctor", phase, cap_doctor)
    _capture("check", phase, cap_check)
    _capture("check-explain", phase, lambda p: cap_check(p, explain=True))
    _capture("check-json", phase, lambda p: cap_check(p, as_json=True))
    _capture("report", phase, cap_report)
    _capture("config-show", phase, cap_config_show)
    _capture("config-path", phase, cap_config_path)
    _capture("logs", phase, cap_logs)

    # Cleanup any temp report dirs created by cap_report.
    for tmp in Path(__file__).parent.glob("_tmp_*"):
        if tmp.is_dir():
            for child in tmp.iterdir():
                child.unlink()
            tmp.rmdir()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
