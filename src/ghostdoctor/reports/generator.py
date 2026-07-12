"""Report generation for GhostDoctor.

Collects the output of every health check (no business logic, no
duplication -- we just call the same ``collect_*`` functions that
``commands/check.py`` uses) and writes two files into ``target_dir``:

    ghostdoctor-report.md      Markdown for humans
    ghostdoctor-report.json    Structured JSON for tooling

The function ``generate_reports`` returns a small typed result so the
caller can report back to the user without dealing with exceptions.
All file-system operations use ``pathlib``; missing directories are
created automatically; write errors are caught and surfaced as a
``status="failed"`` result instead of crashing the CLI.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Final, TypedDict

from ghostdoctor.checks.git import (
    UNKNOWN as GIT_UNKNOWN,
    GitReport,
    collect_git_info,
    git_severity,
)
from ghostdoctor.checks.network import (
    UNKNOWN as NETWORK_UNKNOWN,
    NetworkReport,
    collect_network_info,
    network_severity,
)
from ghostdoctor.checks.node import (
    UNKNOWN as NODE_UNKNOWN,
    NodeReport,
    collect_node_info,
    node_severity,
)
from ghostdoctor.checks.packages import (
    UNKNOWN as PACKAGE_UNKNOWN,
    PackageReport,
    collect_package_info,
    package_severity,
)
from ghostdoctor.checks.python import (
    UNKNOWN as PYTHON_UNKNOWN,
    PythonReport,
    collect_python_info,
    python_severity,
)
from ghostdoctor.checks.storage import (
    UNKNOWN as STORAGE_UNKNOWN,
    StorageReport,
    collect_storage_info,
    storage_severity,
)
from ghostdoctor.checks.system import UNKNOWN as SYSTEM_UNKNOWN, collect_system_info
from ghostdoctor._app_meta import APP_DISPLAY_NAME, APP_VERSION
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

# Output filenames -- both go into ``target_dir``.
_MD_FILENAME: Final[str] = "ghostdoctor-report.md"
_JSON_FILENAME: Final[str] = "ghostdoctor-report.json"


# ---------------------------------------------------------------------------
# Typed return values.
# ---------------------------------------------------------------------------


class ReportFileResult(TypedDict):
    """One written file's outcome."""

    path: str  # absolute path to the written file
    status: str  # "written" | "failed"
    error: str  # empty string on success


class ReportResult(TypedDict):
    """The outcome of ``generate_reports``.

    The reports are written independently; one can succeed while the
    other fails. ``overall_status`` is ``"ok"`` when both files wrote
    successfully, ``"partial"`` when exactly one wrote, ``"failed"``
    when neither did.
    """

    target_dir: str
    markdown: ReportFileResult
    json: ReportFileResult
    overall_status: str
    generated_at: str  # ISO 8601 timestamp


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------


def _build_categories(
    info: dict[str, str],
    storage: StorageReport,
    network: NetworkReport,
    packages: PackageReport,
    python_report: PythonReport,
    node_report: NodeReport,
    git_report: GitReport,
) -> list[CategoryInput]:
    """Build the CategoryInput list using the exact same logic as check.py."""
    return [
        CategoryInput(
            name="System",
            weight=WEIGHTS["System"],
            severity="ok",
            recommendations=list(recommendations_for_system(info)),
        ),
        CategoryInput(
            name="Storage",
            weight=WEIGHTS["Storage"],
            severity=storage_severity(storage),
            recommendations=list(recommendations_for_storage(storage)),
        ),
        CategoryInput(
            name="Network",
            weight=WEIGHTS["Network"],
            severity=network_severity(network),
            recommendations=list(recommendations_for_network(network)),
        ),
        CategoryInput(
            name="Packages",
            weight=WEIGHTS["Packages"],
            severity=package_severity(packages),
            recommendations=list(recommendations_for_packages(packages)),
        ),
        CategoryInput(
            name="Python",
            weight=WEIGHTS["Python"],
            severity=python_severity(python_report),
            recommendations=list(recommendations_for_python(python_report)),
        ),
        CategoryInput(
            name="Node",
            weight=WEIGHTS["Node"],
            severity=node_severity(node_report),
            recommendations=list(recommendations_for_node(node_report)),
        ),
        CategoryInput(
            name="Git",
            weight=WEIGHTS["Git"],
            severity=git_severity(git_report),
            recommendations=list(recommendations_for_git(git_report)),
        ),
    ]


def _safe_write_text(path: Path, content: str) -> ReportFileResult:
    """Write ``content`` to ``path`` and return a typed result.

    Creates parent directories on demand; returns ``"failed"`` with an
    error message rather than raising.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return ReportFileResult(path=str(path), status="written", error="")
    except (OSError, PermissionError) as exc:
        return ReportFileResult(path=str(path), status="failed", error=str(exc))


def _safe_write_json(path: Path, payload: dict[str, Any]) -> ReportFileResult:
    """Serialize ``payload`` to JSON at ``path`` with a typed result."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        text: str = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=False)
        path.write_text(text + "\n", encoding="utf-8")
        return ReportFileResult(path=str(path), status="written", error="")
    except (OSError, PermissionError, TypeError, ValueError) as exc:
        return ReportFileResult(path=str(path), status="failed", error=str(exc))


# ---------------------------------------------------------------------------
# Markdown rendering.
# ---------------------------------------------------------------------------


def _md_kv_section(
    title: str, rows: dict[str, Any], unknown: str = "Unknown"
) -> list[str]:
    """Render a single key/value section in Markdown.

    ``rows`` is the raw TypedDict from a checker, which mixes ``str``
    fields with the structured ``warnings`` list. We coerce each value
    to a string and skip the ``warnings`` key (it's rendered separately
    by ``_md_warning_strip``).
    """
    lines: list[str] = [f"## {title}", ""]
    lines.append("| Status | Field | Value |")
    lines.append("|--------|-------|-------|")
    for label, value in rows.items():
        # ``warnings`` is a list[str] handled by the warning strip below.
        if label == "warnings":
            continue
        shown: str = str(value) if value not in (None, "") else unknown
        is_unknown: bool = shown == unknown
        glyph: str = "❌" if is_unknown else "✅"
        # Escape pipes so values don't break the table.
        escaped: str = shown.replace("|", "\\|")
        lines.append(f"| {glyph} | {label} | {escaped} |")
    lines.append("")
    return lines


def _md_warning_strip(severity: str, warnings: list[str]) -> list[str]:
    """Render the warning strip(s) under a section in Markdown."""
    if not warnings:
        return []
    icon: str = {
        "ok": "✅",
        "warning": "⚠️",
        "critical": "❗",
    }.get(severity, "ℹ️")
    lines: list[str] = [f"**{icon} {severity.title()}**", ""]
    for msg in warnings:
        lines.append(f"- {msg}")
    lines.append("")
    return lines


def _render_markdown(
    *,
    generated_at: str,
    info: dict[str, str],
    storage: StorageReport,
    network: NetworkReport,
    packages: PackageReport,
    python_report: PythonReport,
    node_report: NodeReport,
    git_report: GitReport,
    score: HealthScore,
) -> str:
    """Compose the full Markdown report as a single string."""
    sections: list[str] = []

    # Header.
    sections.append(f"# {APP_DISPLAY_NAME} Health Report")
    sections.append("")
    sections.append(f"_Generated: {generated_at}_")
    sections.append(f"_Version: {APP_VERSION}_")
    sections.append("")

    # System Information.
    sections.extend(_md_kv_section("System Information", info, unknown=SYSTEM_UNKNOWN))

    # Storage Health.
    sections.extend(_md_kv_section("Storage Health", storage, unknown=STORAGE_UNKNOWN))
    sections.extend(_md_warning_strip(storage_severity(storage), storage["warnings"]))

    # Network Health.
    sections.extend(_md_kv_section("Network Health", network, unknown=NETWORK_UNKNOWN))
    sections.extend(_md_warning_strip(network_severity(network), network["warnings"]))

    # Package Manager.
    sections.extend(
        _md_kv_section("Package Manager", packages, unknown=PACKAGE_UNKNOWN)
    )
    sections.extend(_md_warning_strip(package_severity(packages), packages["warnings"]))

    # Python Environment.
    sections.extend(
        _md_kv_section("Python Environment", python_report, unknown=PYTHON_UNKNOWN)
    )
    sections.extend(
        _md_warning_strip(python_severity(python_report), python_report["warnings"])
    )

    # Node.js Environment.
    sections.extend(
        _md_kv_section("Node.js Environment", node_report, unknown=NODE_UNKNOWN)
    )
    sections.extend(
        _md_warning_strip(node_severity(node_report), node_report["warnings"])
    )

    # Git Environment.
    sections.extend(_md_kv_section("Git Environment", git_report, unknown=GIT_UNKNOWN))
    sections.extend(_md_warning_strip(git_severity(git_report), git_report["warnings"]))

    # Health Score.
    sections.append("## Health Score")
    sections.append("")
    sections.append(f"- **Score:** {score['score']} / {score['max_score']}")
    sections.append(f"- **Status:** {score['status']}")
    sections.append("")

    # Per-category breakdown.
    if score["categories"]:
        sections.append("### Category Breakdown")
        sections.append("")
        sections.append("| Category | Weight | Severity | Earned | Penalty |")
        sections.append("|----------|--------|----------|--------|---------|")
        for cat in score["categories"]:
            sections.append(
                f"| {cat['name']} | {cat['weight']} | "
                f"{cat['severity']} | {cat['earned']} | {cat['penalty']} |"
            )
        sections.append("")

    # Recommendations.
    sections.append("## Recommendations")
    sections.append("")
    recs: list[str] = score["recommendations"]
    if recs:
        for rec in recs:
            sections.append(f"- {rec}")
    else:
        sections.append("_No recommendations -- everything looks healthy._")
    sections.append("")

    return "\n".join(sections)


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------


def generate_reports(target_dir: Path | None = None) -> ReportResult:
    """Collect every check and write the Markdown + JSON reports.

    ``target_dir`` defaults to the current working directory. Returns a
    ``ReportResult`` describing what was written; never raises.
    """
    if target_dir is None:
        target_dir = Path.cwd()
    target_dir = target_dir.expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    generated_at: str = datetime.now().astimezone().isoformat(timespec="seconds")

    # 1) Collect every check (no duplication -- same functions as check.py).
    info: dict[str, str] = collect_system_info()
    storage: StorageReport = collect_storage_info()
    network: NetworkReport = collect_network_info()
    packages: PackageReport = collect_package_info()
    python_report: PythonReport = collect_python_info()
    node_report: NodeReport = collect_node_info()
    git_report: GitReport = collect_git_info()

    # 2) Compute the score via the existing engine.
    categories: list[CategoryInput] = _build_categories(
        info,
        storage,
        network,
        packages,
        python_report,
        node_report,
        git_report,
    )
    score: HealthScore = calculate_health_score(categories)

    # 3) Render each format.
    markdown_text: str = _render_markdown(
        generated_at=generated_at,
        info=info,
        storage=storage,
        network=network,
        packages=packages,
        python_report=python_report,
        node_report=node_report,
        git_report=git_report,
        score=score,
    )
    json_payload: dict[str, Any] = build_json_payload(
        generated_at=generated_at,
        info=info,
        storage=storage,
        network=network,
        packages=packages,
        python_report=python_report,
        node_report=node_report,
        git_report=git_report,
        score=score,
    )

    # 4) Write each file independently.
    md_path: Path = target_dir / _MD_FILENAME
    json_path: Path = target_dir / _JSON_FILENAME
    md_result: ReportFileResult = _safe_write_text(md_path, markdown_text)
    json_result: ReportFileResult = _safe_write_json(json_path, json_payload)

    # 5) Compute the overall status.
    statuses: list[str] = [md_result["status"], json_result["status"]]
    if all(s == "written" for s in statuses):
        overall: str = "ok"
    elif any(s == "written" for s in statuses):
        overall = "partial"
    else:
        overall = "failed"

    return ReportResult(
        target_dir=str(target_dir),
        markdown=md_result,
        json=json_result,
        overall_status=overall,
        generated_at=generated_at,
    )


__all__ = [
    "ReportFileResult",
    "ReportResult",
    "generate_reports",
]  # fmt: skip
