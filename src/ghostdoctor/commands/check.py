"""`ghostdoctor check` command.

Runs every registered health check and renders the results through Rich.
Presentation is delegated to ``utils.ui`` so this file stays focused on
orchestration.

Sections (top to bottom):
  1. Health Score summary card   (compact verdict, shown first)
  2. System Information          (Part 3)
  3. Storage Health              (Part 4)
  4. Network Health              (Part 5, skipped in `--quick`)
  5. Package Manager             (Part 6, skipped in `--quick`)
  6. Python Environment          (Part 7)
  7. Node.js Environment         (Part 8)
  8. Git Environment             (Part 9)
  9. Per-section ✔/⚠/✖ recap
 10. Final Health Score breakdown + recommendations
 11. Footer with elapsed time

Flags:
  --explain   Append a one-line "what this means" note under every
              value row. Useful for new users.
  --json      Emit the same JSON payload as ``ghostdoctor report`` and
              exit before rendering any Rich output.
  --quick     Run only the 5 fast local checks (skip network + packages).
  --full      Run all 7 checks (the default).
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from typing import Callable

import typer
from rich.status import Status

from ghostdoctor._app_meta import APP_DISPLAY_NAME
from ghostdoctor.checks.git import UNKNOWN as GIT_UNKNOWN
from ghostdoctor.checks.git import GitReport, collect_git_info, git_severity
from ghostdoctor.checks.network import UNKNOWN as NETWORK_UNKNOWN
from ghostdoctor.checks.network import (
    NetworkReport,
    collect_network_info,
    network_severity,
)
from ghostdoctor.checks.node import UNKNOWN as NODE_UNKNOWN
from ghostdoctor.checks.node import NodeReport, collect_node_info, node_severity
from ghostdoctor.checks.packages import UNKNOWN as PACKAGE_UNKNOWN
from ghostdoctor.checks.packages import (
    PackageReport,
    collect_package_info,
    package_severity,
)
from ghostdoctor.checks.python import UNKNOWN as PYTHON_UNKNOWN
from ghostdoctor.checks.python import PythonReport, collect_python_info, python_severity
from ghostdoctor.checks.storage import UNKNOWN as STORAGE_UNKNOWN
from ghostdoctor.checks.storage import (
    StorageReport,
    collect_storage_info,
    storage_severity,
)
from ghostdoctor.checks.system import UNKNOWN, collect_system_info
from ghostdoctor.utils.health_report import build_json_payload
from ghostdoctor.utils.health_score import (
    CategoryInput,
    HealthScore,
    WEIGHTS,
    calculate_health_score,
)
from ghostdoctor.utils.recommendations import (
    recommendations_for_git,
    recommendations_for_network,
    recommendations_for_node,
    recommendations_for_packages,
    recommendations_for_python,
    recommendations_for_storage,
    recommendations_for_system,
)
from ghostdoctor.utils.ui import (
    announce_section,
    blank_line,
    emit_warning_strips,
    header,
    progress_spinner,
    render_kv_panel,
    section,
    summary_card,
    summary_footer,
    summary_recommendations,
    summary_score,
)


# ---------------------------------------------------------------------------
# Per-check field → display label maps.
# ---------------------------------------------------------------------------

_STORAGE_LABELS: dict[str, str] = {
    "total_space": "Total Space",
    "used": "Used",
    "free": "Free",
    "usage": "Usage",
    "free_pct": "Free %",
    "termux_storage_permission": "Termux Storage Permission",
}
_NETWORK_LABELS: dict[str, str] = {
    "internet": "Internet",
    "dns": "DNS",
    "latency_ms": "Latency (ms)",
    "status": "Status",
}
_PACKAGE_LABELS: dict[str, str] = {
    "pkg_status": "pkg",
    "pkg_path": "pkg Path",
    "apt_status": "apt",
    "apt_path": "apt Path",
    "installed_count": "Installed Packages",
    "upgradeable_count": "Upgradeable Packages",
}
_PYTHON_LABELS: dict[str, str] = {
    "python_status": "Python",
    "version": "Version",
    "executable": "Executable",
    "pip_status": "pip",
    "pip_version": "pip Version",
    "venv_status": "venv",
    "virtual_env": "Virtual Environment",
    "site_packages": "Site Packages",
    "architecture": "Architecture",
}
_NODE_LABELS: dict[str, str] = {
    "node_status": "node",
    "node_path": "node Path",
    "node_version": "node Version",
    "npm_status": "npm",
    "npm_path": "npm Path",
    "npm_version": "npm Version",
    "npx_status": "npx",
    "npx_path": "npx Path",
    "npx_version": "npx Version",
    "pnpm_status": "pnpm",
    "pnpm_path": "pnpm Path",
    "pnpm_version": "pnpm Version",
    "yarn_status": "yarn",
    "yarn_path": "yarn Path",
    "yarn_version": "yarn Version",
    "bun_status": "bun",
    "bun_path": "bun Path",
    "bun_version": "bun Version",
}
_GIT_LABELS: dict[str, str] = {
    "git_status": "Git",
    "version": "Version",
    "executable": "Executable",
    "user_name": "User Name",
    "user_email": "User Email",
    "ssh_key": "SSH Key",
    "global_config": "Global Config",
}


# ---------------------------------------------------------------------------
# Scan-mode constants.
# ---------------------------------------------------------------------------

#: Names of the checks that ``--quick`` skips. These are the checks
#: that touch the network (HTTPS probe, DNS, package-index refresh);
#: everything else is purely local and finishes in milliseconds.
QUICK_SKIP: frozenset[str] = frozenset({"network", "packages"})


def _network_skeleton() -> NetworkReport:
    """Return a NetworkReport-shaped dict of all ``"Unknown"`` values.

    Used as a placeholder when the network check is skipped (``--quick``)
    so the rest of the pipeline can still access ``reports.network``
    without TypeErrors.
    """
    return NetworkReport(
        internet="Unknown",
        dns="Unknown",
        latency_ms="Unknown",
        status="Unknown",
        warnings=[],
    )


def _packages_skeleton() -> PackageReport:
    """Return a PackageReport-shaped dict of all ``"Unknown"`` values.

    Used as a placeholder when the packages check is skipped (``--quick``).
    """
    return PackageReport(
        pkg_status="Unknown",
        pkg_path="Unknown",
        apt_status="Unknown",
        apt_path="Unknown",
        installed_count="Unknown",
        upgradeable_count="Unknown",
        warnings=[],
    )


# ---------------------------------------------------------------------------
# Per-check field → TypedDict key (reverse of the *_LABELS maps).
#
# We use these to look up the original key from a display label so the
# explanation lookup can resolve it back to its dict key.
# ---------------------------------------------------------------------------


def _make_explain_fn(
    check_name: str, labels: dict[str, str]
) -> Callable[[str], str | None] | None:
    """Build an ``explain_fn`` closure for ``render_kv_panel``.

    ``render_kv_panel`` calls the function with the **display label**,
    so we reverse-look-up the original TypedDict key before asking the
    explanation module for the matching note. Returns ``None`` when
    ``--explain`` is off (saves work).
    """
    from ghostdoctor.utils.explanations import explain as _explain_lookup

    label_to_key: dict[str, str] = {label: key for key, label in labels.items()}

    def _fn(label: str) -> str | None:
        key: str | None = label_to_key.get(label)
        if key is None:
            return None
        return _explain_lookup(check_name, key)

    return _fn


# ---------------------------------------------------------------------------
# Collection + scoring.
# ---------------------------------------------------------------------------


class CollectedReports:
    """Bag of every report collected by ``check``.

    Used to keep the public ``run`` function readable; the helpers
    below unpack what they need.
    """

    def __init__(
        self,
        info: dict[str, str],
        storage: StorageReport,
        network: NetworkReport,
        packages: PackageReport,
        python_report: PythonReport,
        node_report: NodeReport,
        git_report: GitReport,
    ) -> None:
        self.info = info
        self.storage = storage
        self.network = network
        self.packages = packages
        self.python_report = python_report
        self.node_report = node_report
        self.git_report = git_report

    @property
    def storage_severity(self) -> str:
        return storage_severity(self.storage)

    @property
    def network_severity(self) -> str:
        return network_severity(self.network)

    @property
    def packages_severity(self) -> str:
        return package_severity(self.packages)

    @property
    def python_severity(self) -> str:
        return python_severity(self.python_report)

    @property
    def node_severity(self) -> str:
        return node_severity(self.node_report)

    @property
    def git_severity(self) -> str:
        return git_severity(self.git_report)


def _compute_score(
    reports: CollectedReports, *, skipped: frozenset[str] = frozenset()
) -> HealthScore:
    """Compute the HealthScore from the collected reports.

    ``skipped`` is the set of category names the user opted out of
    (via ``--quick``). For each skipped category the weight is
    zeroed so the score isn't punished for not being measured, and
    a ``skipped=True`` flag is propagated to ``CategoryScore`` for
    the UI to render a neutral dash.
    """
    categories: list[CategoryInput] = [
        CategoryInput(
            name="System",
            weight=WEIGHTS["System"],
            severity="ok",
            recommendations=list(recommendations_for_system(reports.info)),
        ),
        CategoryInput(
            name="Storage",
            weight=WEIGHTS["Storage"],
            severity=reports.storage_severity,
            recommendations=list(recommendations_for_storage(reports.storage)),
        ),
        CategoryInput(
            name="Network",
            weight=WEIGHTS["Network"],
            severity=reports.network_severity,
            recommendations=list(recommendations_for_network(reports.network)),
            skipped=("network" in skipped),
        ),
        CategoryInput(
            name="Packages",
            weight=WEIGHTS["Packages"],
            severity=reports.packages_severity,
            recommendations=list(recommendations_for_packages(reports.packages)),
            skipped=("packages" in skipped),
        ),
        CategoryInput(
            name="Python",
            weight=WEIGHTS["Python"],
            severity=reports.python_severity,
            recommendations=list(recommendations_for_python(reports.python_report)),
        ),
        CategoryInput(
            name="Node",
            weight=WEIGHTS["Node"],
            severity=reports.node_severity,
            recommendations=list(recommendations_for_node(reports.node_report)),
        ),
        CategoryInput(
            name="Git",
            weight=WEIGHTS["Git"],
            severity=reports.git_severity,
            recommendations=list(recommendations_for_git(reports.git_report)),
        ),
    ]
    return calculate_health_score(categories)


# ---------------------------------------------------------------------------
# Per-section rendering.
# ---------------------------------------------------------------------------


def _render_section(
    title: str,
    rows: dict[str, str],
    warnings: list[str],
    severity: str,
    explain_fn: Callable[[str], str | None] | None,
    *,
    unknown: str = "Unknown",
) -> None:
    """Render one section: panel + warning strips."""
    render_kv_panel(title, rows, unknown=unknown, explain_fn=explain_fn)
    emit_warning_strips(severity, warnings)


def _render_all_sections(
    reports: CollectedReports,
    *,
    explain: bool,
    skipped: frozenset[str] = frozenset(),
) -> None:
    """Render the seven detail sections in order, optionally annotated.

    Categories whose names appear in ``skipped`` are not rendered at
    all -- the user opted out of measuring them, so a panel full of
    "Unknown" rows would be misleading.
    """
    section("System Information")
    if explain:
        # System has no label map (fields are free-form), so the label
        # passed to the explain fn IS the field key. We capture the
        # module-level ``explain`` function (not the bool parameter of
        # the same name) by binding it to a different local name.
        from ghostdoctor.utils.explanations import explain as _explain_lookup

        def _system_explain(label: str) -> str | None:
            return _explain_lookup("system", label)

        render_kv_panel(
            "System Information",
            reports.info,
            unknown=UNKNOWN,
            explain_fn=_system_explain,
        )
    else:
        render_kv_panel("System Information", reports.info, unknown=UNKNOWN)

    section("Storage Health")
    _render_section(
        "Storage Health",
        {label: reports.storage[key] for key, label in _STORAGE_LABELS.items()},
        reports.storage["warnings"],
        reports.storage_severity,
        _make_explain_fn("storage", _STORAGE_LABELS) if explain else None,
        unknown=STORAGE_UNKNOWN,
    )

    if "network" not in skipped:
        section("Network Health")
        _render_section(
            "Network Health",
            {label: reports.network[key] for key, label in _NETWORK_LABELS.items()},
            reports.network["warnings"],
            reports.network_severity,
            _make_explain_fn("network", _NETWORK_LABELS) if explain else None,
            unknown=NETWORK_UNKNOWN,
        )

    if "packages" not in skipped:
        section("Package Manager")
        _render_section(
            "Package Manager",
            {label: reports.packages[key] for key, label in _PACKAGE_LABELS.items()},
            reports.packages["warnings"],
            reports.packages_severity,
            _make_explain_fn("packages", _PACKAGE_LABELS) if explain else None,
            unknown=PACKAGE_UNKNOWN,
        )

    section("Python Environment")
    _render_section(
        "Python Environment",
        {label: reports.python_report[key] for key, label in _PYTHON_LABELS.items()},
        reports.python_report["warnings"],
        reports.python_severity,
        _make_explain_fn("python", _PYTHON_LABELS) if explain else None,
        unknown=PYTHON_UNKNOWN,
    )

    section("Node.js Environment")
    _render_section(
        "Node.js Environment",
        {label: reports.node_report[key] for key, label in _NODE_LABELS.items()},
        reports.node_report["warnings"],
        reports.node_severity,
        _make_explain_fn("node", _NODE_LABELS) if explain else None,
        unknown=NODE_UNKNOWN,
    )

    section("Git Environment")
    _render_section(
        "Git Environment",
        {label: reports.git_report[key] for key, label in _GIT_LABELS.items()},
        reports.git_report["warnings"],
        reports.git_severity,
        _make_explain_fn("git", _GIT_LABELS) if explain else None,
        unknown=GIT_UNKNOWN,
    )


def _render_recap(
    reports: CollectedReports,
    *,
    skipped: frozenset[str] = frozenset(),
) -> None:
    """Print the per-section ✔/⚠/✖ recap line.

    Skipped sections print a dim ``—`` instead of a severity glyph
    so the user can tell at a glance which checks weren't measured.
    """
    from ghostdoctor.utils.console import console as _shared_console

    blank_line()
    pairs: list[tuple[str, str]] = [
        ("System", "ok"),
        ("Storage", reports.storage_severity),
        ("Network", reports.network_severity),
        ("Packages", reports.packages_severity),
        ("Python", reports.python_severity),
        ("Node", reports.node_severity),
        ("Git", reports.git_severity),
    ]
    for name, sev in pairs:
        if name.lower() in skipped:
            _shared_console.print(f"[dim]— {name}[/dim]")
        else:
            announce_section(name, sev)


def _render_final_score(score: HealthScore) -> None:
    """Render the bottom-of-page Health Score breakdown + recommendations."""
    blank_line()
    section("Health Score")
    summary_score(score["score"], score["max_score"], score["status"])
    blank_line()
    summary_recommendations(score["recommendations"])


# ---------------------------------------------------------------------------
# Public entry point.
# ---------------------------------------------------------------------------


def run(
    json_output: bool = typer.Option(
        False,
        "--json",
        help=(
            "Emit the same JSON payload as `ghostdoctor report` and exit "
            "before rendering any Rich UI."
        ),
    ),
    explain: bool = typer.Option(
        False,
        "--explain",
        help=(
            "Append a one-line 'what this means' note under every value "
            "in every section."
        ),
    ),
    quick: bool = typer.Option(
        False,
        "--quick",
        help=(
            "Run only the 5 fast local checks (skip the network probe "
            "and the package-index refresh). Combine freely with "
            "--explain / --json."
        ),
    ),
    full: bool = typer.Option(
        False,
        "--full",
        help="Run all 7 health checks (the default).",
    ),
) -> None:
    """Execute every health check and render the results + summary."""
    if quick and full:
        raise typer.BadParameter("Cannot pass both --quick and --full. Pick one.")

    # Resolve the effective skip set. --quick skips the two remote-
    # touching checks; --full and the default both run everything.
    if quick:
        skipped: frozenset[str] = QUICK_SKIP
    else:
        skipped = frozenset()

    started: float = time.perf_counter()

    # 1) Collect. The spinner is driven by the real severity of each
    #    completed check so it never lies to the user. For --json we
    #    still collect (so the score can be computed) but we skip the
    #    spinner entirely -- the user gets clean JSON.
    info: dict[str, str] = {}
    storage: StorageReport = {}  # type: ignore[assignment]
    network: NetworkReport = _network_skeleton() if "network" in skipped else {}
    packages: PackageReport = _packages_skeleton() if "packages" in skipped else {}
    python_report: PythonReport = {}
    node_report: NodeReport = {}
    git_report: GitReport = {}

    if json_output:
        info = collect_system_info()
        storage = collect_storage_info()
        if "network" not in skipped:
            network = collect_network_info()
        if "packages" not in skipped:
            packages = collect_package_info()
        python_report = collect_python_info()
        node_report = collect_node_info()
        git_report = collect_git_info()
    else:
        # Header (matches the spec's example flow) + spinner.
        header(APP_DISPLAY_NAME, subtitle="Running checks...")
        with progress_spinner("Running checks...") as status:
            info = collect_system_info()
            _set_status(status, "System", "ok")
            storage = collect_storage_info()
            _set_status(status, "Storage", storage_severity(storage))
            if "network" not in skipped:
                network = collect_network_info()
                _set_status(status, "Network", network_severity(network))
            if "packages" not in skipped:
                packages = collect_package_info()
                _set_status(status, "Packages", package_severity(packages))
            python_report = collect_python_info()
            _set_status(status, "Python", python_severity(python_report))
            node_report = collect_node_info()
            _set_status(status, "Node.js", node_severity(node_report))
            git_report = collect_git_info()
            _set_status(status, "Git", git_severity(git_report))

        # After the spinner exits the buffer is flushed; print a blank
        # line so the panels below don't crowd the last status line.
        blank_line()

    reports = CollectedReports(
        info=info,
        storage=storage,
        network=network,
        packages=packages,
        python_report=python_report,
        node_report=node_report,
        git_report=git_report,
    )

    # 2) Score (computed once, reused for the card + bottom panel).
    score: HealthScore = _compute_score(reports, skipped=skipped)

    # 3) --json exits before any Rich UI is rendered -- the user gets
    #    the structured payload only, no panels / spinners / recap.
    if json_output:
        payload: dict = build_json_payload(
            generated_at=datetime.now().astimezone().isoformat(timespec="seconds"),
            info=reports.info,
            storage=reports.storage,
            network=reports.network,
            packages=reports.packages,
            python_report=reports.python_report,
            node_report=reports.node_report,
            git_report=reports.git_report,
            score=score,
        )
        # Mark skipped categories in the payload so consumers can tell
        # "I didn't measure this" from "this is bad".
        for key in skipped:
            if key in payload:
                payload[key]["skipped"] = True  # type: ignore[index]
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        sys.stdout.flush()
        raise typer.Exit(code=0)

    # 4) Compact summary card at the top -- the user sees the verdict
    #    immediately before the seven detail sections.
    summary_card(score)
    blank_line()

    # 5) Seven detail sections (optionally annotated), minus the
    #    skipped ones.
    _render_all_sections(reports, explain=explain, skipped=skipped)

    # 6) Per-section ✔/⚠/✖ recap.
    _render_recap(reports, skipped=skipped)

    # 7) Footer + final breakdown.
    summary_footer(time.perf_counter() - started)
    _render_final_score(score)


# ---------------------------------------------------------------------------
# Helpers used inside ``run`` for the spinner message.
# ---------------------------------------------------------------------------


def _set_status(status: Status, name: str, severity: str) -> None:
    """Update the spinner with a coloured ``[✔] Storage`` style message.

    Honours the same severity → colour mapping as the rest of the UI so
    the live progress matches the final recap.
    """
    from ghostdoctor.utils.ui import severity_color, severity_glyph

    color: str = severity_color(severity)
    glyph: str = severity_glyph(severity)
    status.update(f"[{color}]{glyph} {name}[/{color}]")


if __name__ == "__main__":
    run()
