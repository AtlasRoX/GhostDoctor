"""Tests for ``utils.health_report.build_json_payload``.

The payload is shared between ``ghostdoctor report`` and
``ghostdoctor check --json`` so the shape needs to stay stable.
"""

from __future__ import annotations

from ghostdoctor.checks.git import GitReport, collect_git_info, git_severity
from ghostdoctor.checks.network import (
    NetworkReport,
    collect_network_info,
    network_severity,
)
from ghostdoctor.checks.node import NodeReport, collect_node_info, node_severity
from ghostdoctor.checks.packages import (
    PackageReport,
    collect_package_info,
    package_severity,
)
from ghostdoctor.checks.python import PythonReport, collect_python_info, python_severity
from ghostdoctor.checks.storage import (
    StorageReport,
    collect_storage_info,
    storage_severity,
)
from ghostdoctor.checks.system import collect_system_info
from ghostdoctor.utils.health_report import build_json_payload
from ghostdoctor.utils.health_score import (
    calculate_health_score,
    CategoryInput,
    WEIGHTS,
)


def _score_for_reports(
    info: dict[str, str],
    storage: StorageReport,
    network: NetworkReport,
    packages: PackageReport,
    python_report: PythonReport,
    node_report: NodeReport,
    git_report: GitReport,
):
    """Build the same HealthScore that the real CLI builds."""
    categories = [
        CategoryInput(
            name="System",
            weight=WEIGHTS["System"],
            severity="ok",
            recommendations=[],
        ),
        CategoryInput(
            name="Storage",
            weight=WEIGHTS["Storage"],
            severity=storage_severity(storage),
            recommendations=[],
        ),
        CategoryInput(
            name="Network",
            weight=WEIGHTS["Network"],
            severity=network_severity(network),
            recommendations=[],
        ),
        CategoryInput(
            name="Packages",
            weight=WEIGHTS["Packages"],
            severity=package_severity(packages),
            recommendations=[],
        ),
        CategoryInput(
            name="Python",
            weight=WEIGHTS["Python"],
            severity=python_severity(python_report),
            recommendations=[],
        ),
        CategoryInput(
            name="Node",
            weight=WEIGHTS["Node"],
            severity=node_severity(node_report),
            recommendations=[],
        ),
        CategoryInput(
            name="Git",
            weight=WEIGHTS["Git"],
            severity=git_severity(git_report),
            recommendations=[],
        ),
    ]
    return calculate_health_score(categories)


def test_build_json_payload_has_top_level_keys() -> None:
    """The payload must contain the documented top-level keys."""
    info = collect_system_info()
    storage = collect_storage_info()
    network = collect_network_info()
    packages = collect_package_info()
    python_report = collect_python_info()
    node_report = collect_node_info()
    git_report = collect_git_info()
    score = _score_for_reports(
        info, storage, network, packages, python_report, node_report, git_report
    )

    payload = build_json_payload(
        generated_at="2026-01-01T00:00:00+00:00",
        info=info,
        storage=storage,
        network=network,
        packages=packages,
        python_report=python_report,
        node_report=node_report,
        git_report=git_report,
        score=score,
    )

    for key in (
        "meta",
        "system",
        "storage",
        "network",
        "packages",
        "python",
        "node",
        "git",
        "health_score",
    ):
        assert key in payload, f"missing top-level key: {key}"


def test_build_json_payload_meta_is_correct() -> None:
    """``meta`` carries the app name, version, and ISO timestamp."""
    info = collect_system_info()
    storage = collect_storage_info()
    network = collect_network_info()
    packages = collect_package_info()
    python_report = collect_python_info()
    node_report = collect_node_info()
    git_report = collect_git_info()
    score = _score_for_reports(
        info, storage, network, packages, python_report, node_report, git_report
    )

    payload = build_json_payload(
        generated_at="2026-07-12T00:00:00+00:00",
        info=info,
        storage=storage,
        network=network,
        packages=packages,
        python_report=python_report,
        node_report=node_report,
        git_report=git_report,
        score=score,
    )

    assert payload["meta"]["generated_at"] == "2026-07-12T00:00:00+00:00"
    assert payload["meta"]["app"] == "ghostdoctor"
    assert payload["meta"]["version"] == "0.1.0"


def test_build_json_payload_severities_present_per_check() -> None:
    """Every category entry must carry its own severity string."""
    info = collect_system_info()
    storage = collect_storage_info()
    network = collect_network_info()
    packages = collect_package_info()
    python_report = collect_python_info()
    node_report = collect_node_info()
    git_report = collect_git_info()
    score = _score_for_reports(
        info, storage, network, packages, python_report, node_report, git_report
    )

    payload = build_json_payload(
        generated_at="2026-07-12T00:00:00+00:00",
        info=info,
        storage=storage,
        network=network,
        packages=packages,
        python_report=python_report,
        node_report=node_report,
        git_report=git_report,
        score=score,
    )

    for key in ("storage", "network", "packages", "python", "node", "git"):
        assert "severity" in payload[key]
        assert payload[key]["severity"] in {"ok", "warning", "critical", "unknown"}


def test_build_json_payload_health_score_shape() -> None:
    """``health_score`` mirrors the HealthScore TypedDict shape."""
    info = collect_system_info()
    storage = collect_storage_info()
    network = collect_network_info()
    packages = collect_package_info()
    python_report = collect_python_info()
    node_report = collect_node_info()
    git_report = collect_git_info()
    score = _score_for_reports(
        info, storage, network, packages, python_report, node_report, git_report
    )

    payload = build_json_payload(
        generated_at="2026-07-12T00:00:00+00:00",
        info=info,
        storage=storage,
        network=network,
        packages=packages,
        python_report=python_report,
        node_report=node_report,
        git_report=git_report,
        score=score,
    )

    hs = payload["health_score"]
    assert hs["score"] == score["score"]
    assert hs["max_score"] == score["max_score"]
    assert hs["status"] == score["status"]
    assert list(hs["categories"]) == list(score["categories"])
    assert list(hs["recommendations"]) == list(score["recommendations"])


def test_build_json_payload_is_json_serialisable() -> None:
    """The full payload must round-trip through ``json.dumps`` cleanly."""
    import json

    info = collect_system_info()
    storage = collect_storage_info()
    network = collect_network_info()
    packages = collect_package_info()
    python_report = collect_python_info()
    node_report = collect_node_info()
    git_report = collect_git_info()
    score = _score_for_reports(
        info, storage, network, packages, python_report, node_report, git_report
    )

    payload = build_json_payload(
        generated_at="2026-07-12T00:00:00+00:00",
        info=info,
        storage=storage,
        network=network,
        packages=packages,
        python_report=python_report,
        node_report=node_report,
        git_report=git_report,
        score=score,
    )

    # Should not raise.
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    # And the deserialised payload should match the original.
    assert json.loads(text) == payload
