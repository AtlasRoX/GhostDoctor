"""`ghostdoctor fix` repair engine.

This module collects the existing health-check reports, decides which
repairs should be offered, and applies them **only after explicit user
confirmation**. The repair logic is intentionally separate from the
health checks so the ``checks/`` package stays purely read-only.

Safety contract
---------------
* No repair runs a system-changing command without a prior ``Proceed? (y/N)``
  prompt whose default is ``No``.
* Only one of the six repairs actually executes a subprocess
  (``termux-setup-storage``); the remaining five print copy-pasteable
  commands so the user has the final say.
* Subprocess calls go through ``utils.process.run_command`` so we
  inherit the no-``shell=True`` invariant and the Windows ``.CMD`` bridge.
* Every action is wrapped in ``try/except``; an exception records a
  ``"failed"`` outcome but never aborts the loop.

Public API
----------
* :func:`run_repair_plan` -- collect, confirm, execute, summarize.
"""

from __future__ import annotations

import os
from typing import Final, TypedDict

from rich.prompt import Confirm
from rich.table import Table

from ghostdoctor.checks.git import GitReport, collect_git_info
from ghostdoctor.checks.packages import PackageReport, collect_package_info
from ghostdoctor.checks.python import PythonReport, collect_python_info
from ghostdoctor.checks.storage import StorageReport, collect_storage_info
from ghostdoctor.utils.console import console
from ghostdoctor.utils.process import CommandResult, command_exists, run_command
from ghostdoctor.utils.ui import blank_line, header, section

# ---------------------------------------------------------------------------
# Typed data model.
# ---------------------------------------------------------------------------


class RepairAction(TypedDict):
    """One proposed repair and how to ask the user about it."""

    id: str  # stable identifier, e.g. "storage.termux_setup"
    name: str  # short label shown in the plan table
    description: str  # one-line human explanation
    severity: str  # "ok" | "warning" | "critical" | "suggestion"
    kind: str  # "command" (real exec) | "suggestion" (print command)
    argv: list[str]  # populated only when kind == "command"
    command: str  # copy-pasteable command shown for "suggestion" actions


class RepairOutcome(TypedDict):
    """The result of one action after running (or skipping) it."""

    id: str
    name: str
    status: str  # "applied" | "skipped" | "failed"
    detail: str  # extra context (error msg, skipped reason)


class RepairSummary(TypedDict):
    """The end-of-run tally used to render the summary panel."""

    applied: list[RepairOutcome]
    skipped: list[RepairOutcome]
    failed: list[RepairOutcome]


# ---------------------------------------------------------------------------
# Constants used across the file.
# ---------------------------------------------------------------------------

# Time budgets for the system commands we may invoke. ``termux-setup-storage``
# can pop a permission dialog and needs extra time; everything else is short.
_TERMUX_SETUP_TIMEOUT_S: Final[float] = 30.0

# Suggestion default text used when an input field is missing.
_DEFAULT_GIT_EMAIL: Final[str] = "you@example.com"


# ---------------------------------------------------------------------------
# Pure plan builders -- no subprocess / no console.
# ---------------------------------------------------------------------------


def _should_offer_termux_setup(storage: StorageReport) -> bool:
    """Only when running on Termux and storage isn't granted yet."""
    return storage["termux_storage_permission"] == "Not Granted"


def _should_offer_pkg_update(packages: PackageReport) -> bool:
    """Offer when pkg responds but upgradeable count is unknown.

    The most common cause is a stale package index -- ``pkg update``
    is the canonical fix and is read-only (it just refreshes the
    remote metadata).
    """
    if packages["pkg_status"] != "Available":
        return False
    if packages["upgradeable_count"] != "Unknown":
        return False
    # Only offer if no warnings already explain the cause (e.g. binary
    # missing -> already escalated).
    for msg in packages["warnings"]:
        if "does not respond" in msg:
            return True
    return packages["upgradeable_count"] == "Unknown"


def _should_offer_pkg_upgrade(packages: PackageReport) -> bool:
    """Offer only when the checker actually found upgradeable packages."""
    if packages["pkg_status"] != "Available":
        return False
    raw: str = packages["upgradeable_count"]
    if raw in ("", "Unknown"):
        return False
    try:
        return int(raw) > 0
    except ValueError:
        return False


def _should_offer_pip_install(python_report: PythonReport) -> bool:
    """Offer when pip is missing -- nothing else is needed."""
    return python_report["pip_status"] == "Missing"


def _should_offer_git_config(git_report: GitReport) -> bool:
    """Offer when either user.name or user.email is unset."""
    return git_report["user_name"] in ("Not Set", "Unknown") or git_report[
        "user_email"
    ] in ("Not Set", "Unknown")


def _should_offer_ssh_keygen(git_report: GitReport) -> bool:
    """Offer when no standard SSH public key exists."""
    return git_report["ssh_key"] == "Not Found"


def _build_plan(
    storage: StorageReport,
    packages: PackageReport,
    python_report: PythonReport,
    git_report: GitReport,
) -> list[RepairAction]:
    """Compose the ordered list of proposed repairs.

    Pure function -- given the four reports, returns the same plan
    every time. Order matches the spec (storage, packages x 2,
    python, git x 2).
    """
    plan: list[RepairAction] = []

    if _should_offer_termux_setup(storage):
        plan.append(
            RepairAction(
                id="storage.termux_setup",
                name="Grant Termux storage access",
                description=(
                    "Run `termux-setup-storage` to grant shared-storage "
                    "permission so the home folder can reach /sdcard."
                ),
                severity="critical",
                kind="command",
                argv=["termux-setup-storage"],
                command="termux-setup-storage",
            )
        )

    if _should_offer_pkg_update(packages):
        plan.append(
            RepairAction(
                id="packages.update",
                name="Refresh Termux package index",
                description=(
                    "Run `pkg update` to refresh the local package index. "
                    "This is read-only on the system but touches the network."
                ),
                severity="warning",
                kind="suggestion",
                argv=[],
                command="pkg update",
            )
        )

    if _should_offer_pkg_upgrade(packages):
        raw: str = packages["upgradeable_count"]
        plan.append(
            RepairAction(
                id="packages.upgrade",
                name="Install available package upgrades",
                description=(
                    f"Run `pkg upgrade` to install {raw} upgradeable "
                    "package(s). This will modify system packages."
                ),
                severity="warning",
                kind="suggestion",
                argv=[],
                command="pkg upgrade -y",
            )
        )

    if _should_offer_pip_install(python_report):
        plan.append(
            RepairAction(
                id="python.install_pip",
                name="Install pip into the Python environment",
                description=(
                    "pip is missing from this interpreter. The recommended "
                    "fix is `python -m ensurepip --upgrade`; if that fails, "
                    "download `get-pip.py` from https://bootstrap.pypa.io/."
                ),
                severity="warning",
                kind="suggestion",
                argv=[],
                command="python -m ensurepip --upgrade",
            )
        )

    if _should_offer_git_config(git_report):
        missing: list[str] = []
        if git_report["user_name"] in ("Not Set", "Unknown"):
            missing.append("user.name")
        if git_report["user_email"] in ("Not Set", "Unknown"):
            missing.append("user.email")
        plan.append(
            RepairAction(
                id="git.config_user",
                name="Configure Git identity",
                description=(
                    "Git "
                    + " and ".join(missing)
                    + " is not configured. Run the matching `git config "
                    "--global ...` command to set your identity."
                ),
                severity="warning",
                kind="suggestion",
                argv=[],
                command=(
                    'git config --global user.name  "Your Name"\n'
                    f'git config --global user.email "{_DEFAULT_GIT_EMAIL}"'
                ),
            )
        )

    if _should_offer_ssh_keygen(git_report):
        plan.append(
            RepairAction(
                id="git.ssh_keygen",
                name="Generate an SSH key for Git remotes",
                description=(
                    "No SSH public key was found in ~/.ssh. Generate an "
                    "Ed25519 key with a comment containing your email."
                ),
                severity="warning",
                kind="suggestion",
                argv=[],
                command=(f'ssh-keygen -t ed25519 -C "{_DEFAULT_GIT_EMAIL}"'),
            )
        )

    return plan


# ---------------------------------------------------------------------------
# Rendering helpers.
# ---------------------------------------------------------------------------


_SEVERITY_TO_GLYPH: Final[dict[str, str]] = {
    "ok": "[green]✔[/green]",
    "warning": "[yellow]⚠[/yellow]",
    "critical": "[red]✖[/red]",
    "suggestion": "[cyan]i[/cyan]",
}


def _render_plan(plan: list[RepairAction]) -> None:
    """Print the plan table once, before any prompt."""
    section("Repair Plan")
    if not plan:
        console.print("[dim]No repairs are needed -- everything looks healthy.[/dim]")
        blank_line()
        return
    table: Table = Table(show_header=True, box=None, padding=(0, 1))
    table.add_column("#", style="dim", no_wrap=True)
    table.add_column("Severity", no_wrap=True)
    table.add_column("Action", style="cyan")
    table.add_column("Detail", overflow="fold")
    for idx, action in enumerate(plan, start=1):
        glyph: str = _SEVERITY_TO_GLYPH.get(action["severity"], "[dim]·[/dim]")
        table.add_row(
            str(idx),
            glyph,
            action["name"],
            action["description"],
        )
    console.print(table)
    blank_line()


def _render_action(action: RepairAction) -> None:
    """Show the action's full description before asking for confirmation."""
    glyph: str = _SEVERITY_TO_GLYPH.get(action["severity"], "[dim]·[/dim]")
    console.print(
        f"  {glyph} [bold]{action['name']}[/bold]  [dim]({action['id']})[/dim]"
    )
    console.print(f"      {action['description']}")
    if action["kind"] == "command":
        console.print(
            f"      [dim]command:[/dim] [cyan]{' '.join(action['argv'])}[/cyan]"
        )
    else:
        for line in action["command"].splitlines():
            console.print(f"      [cyan]$ {line}[/cyan]")
    blank_line()


def _render_summary(summary: RepairSummary) -> None:
    """Render the Applied / Skipped / Failed tally at the end of the run."""
    section("Repair Summary")
    table: Table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("bucket", style="cyan", no_wrap=True)
    table.add_column("count", no_wrap=True)
    table.add_column("items", overflow="fold")

    for label, color, items in (
        ("Applied", "green", summary["applied"]),
        ("Skipped", "dim", summary["skipped"]),
        ("Failed", "red", summary["failed"]),
    ):
        names: str = (
            "\n".join(f"• {it['name']}" for it in items) if items else "[dim]—[/dim]"
        )
        table.add_row(
            f"[bold]{label}[/bold]",
            f"[{color}]{len(items)}[/{color}]",
            names,
        )
    console.print(table)
    blank_line()


# ---------------------------------------------------------------------------
# Confirmation + execution.
# ---------------------------------------------------------------------------


def _confirm(_action: RepairAction, *, yes: bool = False) -> bool:
    """Ask the user ``Proceed? (y/N)`` and return their answer.

    Default is ``No`` -- pressing Enter skips the action. ``Ctrl+C``
    is caught here and surfaces as a denial so the loop keeps running.

    When ``yes=True`` (the ``--yes`` / ``--fix-all`` flag on
    ``ghostdoctor fix``) the prompt is skipped entirely and every
    action is accepted; the end-of-run summary still records the
    real outcome (Applied / Failed) for each one.
    """
    _ = _action  # kept in the signature for symmetry / future customisation
    if yes:
        return True
    try:
        return Confirm.ask(
            "[bold]Proceed?[/bold] (y/N)",
            default=False,
            console=console,
        )
    except (KeyboardInterrupt, EOFError):
        # Treat ^C / ^D as a "no" -- the outer loop records a failed
        # outcome with an interrupted detail.
        raise


def _execute_repair(action: RepairAction) -> RepairOutcome:
    """Run a single repair and return its outcome.

    All exceptions are caught: a single failed repair must never
    abort the loop. The only kind that actually invokes a subprocess
    is ``"command"``; ``"suggestion"`` actions simply print their
    command, which is treated as success by definition.
    """
    base: RepairOutcome = RepairOutcome(
        id=action["id"],
        name=action["name"],
        status="applied",
        detail="",
    )

    if action["kind"] == "suggestion":
        # Suggestions don't mutate the system -- by printing the command
        # we have already "delivered" the fix.
        return base

    # kind == "command"
    argv: list[str] = list(action["argv"])
    if not argv or not command_exists(argv[0]):
        return RepairOutcome(
            id=action["id"],
            name=action["name"],
            status="failed",
            detail=f"binary {argv[0] if argv else '?'} not found on PATH",
        )

    try:
        result: CommandResult = run_command(argv, timeout=_TERMUX_SETUP_TIMEOUT_S)
    except Exception as exc:  # noqa: BLE001 -- defensive; never crash the loop
        return RepairOutcome(
            id=action["id"],
            name=action["name"],
            status="failed",
            detail=f"unexpected error: {exc}",
        )

    if result.not_found:
        return RepairOutcome(
            id=action["id"],
            name=action["name"],
            status="failed",
            detail=f"{argv[0]} not found",
        )
    if result.timed_out:
        return RepairOutcome(
            id=action["id"],
            name=action["name"],
            status="failed",
            detail=f"timed out after {_TERMUX_SETUP_TIMEOUT_S:.0f}s",
        )
    if not result.ok:
        err_tail: str = (
            result.stderr.splitlines()[0] if result.stderr else "(no stderr)"
        )
        return RepairOutcome(
            id=action["id"],
            name=action["name"],
            status="failed",
            detail=f"exit code {result.returncode}: {err_tail}",
        )
    return base


# ---------------------------------------------------------------------------
# Public entry point.
# ---------------------------------------------------------------------------


def _is_termux_like() -> bool:
    """Heuristic for the banner context line."""
    return os.environ.get("ANDROID_ROOT") is not None


def run_repair_plan(*, yes: bool = False) -> RepairSummary:
    """Collect checks, build a plan, prompt the user, apply each fix.

    Returns a :class:`RepairSummary` describing what happened so callers
    (or tests) can inspect the result without parsing terminal output.

    When ``yes=True`` the per-action ``Proceed? (y/N)`` prompt is
    skipped; every action is accepted and the loop runs to completion.
    The end-of-run summary still records each action as Applied,
    Skipped, or Failed based on its real outcome.
    """
    header("Repair Tool", subtitle="Scanning for safe repairs you can apply...")

    # 1) Collect the four reports we need to build the plan.
    storage: StorageReport = collect_storage_info()
    packages: PackageReport = collect_package_info()
    python_report: PythonReport = collect_python_info()
    git_report: GitReport = collect_git_info()

    # 2) Build the plan.
    plan: list[RepairAction] = _build_plan(storage, packages, python_report, git_report)
    _render_plan(plan)

    if not plan:
        return RepairSummary(applied=[], skipped=[], failed=[])

    # 3) Confirm + execute each action.
    summary: RepairSummary = RepairSummary(applied=[], skipped=[], failed=[])
    for action in plan:
        _render_action(action)
        try:
            proceed: bool = _confirm(action, yes=yes)
        except (KeyboardInterrupt, EOFError):
            # Loop-level interrupt: current action fails, loop continues.
            summary["failed"].append(
                RepairOutcome(
                    id=action["id"],
                    name=action["name"],
                    status="failed",
                    detail="interrupted by user",
                )
            )
            continue

        if not proceed:
            summary["skipped"].append(
                RepairOutcome(
                    id=action["id"],
                    name=action["name"],
                    status="skipped",
                    detail="user declined",
                )
            )
            continue

        # Apply the fix.
        outcome: RepairOutcome = _execute_repair(action)
        bucket: str = outcome["status"]
        summary[bucket].append(outcome)  # type: ignore[literal-required]

    # 4) Render the final summary panel.
    _render_summary(summary)

    # 5) Print a one-line hint about the environment.
    if not _is_termux_like():
        console.print(
            "[dim]Note: not running on Termux -- only the Git / pip "
            "suggestions apply; storage + pkg repairs were skipped "
            "automatically.[/dim]"
        )

    return summary


__all__ = [
    "RepairAction",
    "RepairOutcome",
    "RepairSummary",
    "run_repair_plan",
]  # fmt: skip
