"""Shared JSON-payload builder for the health report.

Lifted from :mod:`reports.generator` so that ``commands/check.py``
(``--json``) can emit the exact same structured payload without
depending on the report file-writer. The file-writing logic stays in
``reports/generator.py``; this module is **purely** about shape.
"""

from __future__ import annotations

from typing import Any

from ghostdoctor._app_meta import APP_NAME, APP_VERSION
from ghostdoctor.checks.git import GitReport, git_severity
from ghostdoctor.checks.network import NetworkReport, network_severity
from ghostdoctor.checks.node import NodeReport, node_severity
from ghostdoctor.checks.packages import PackageReport, package_severity
from ghostdoctor.checks.python import PythonReport, python_severity
from ghostdoctor.checks.storage import StorageReport, storage_severity
from ghostdoctor.utils.health_score import HealthScore


def build_json_payload(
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
) -> dict[str, Any]:
    """Compose the structured JSON payload (one dict, easy to serialise).

    Shape::

        {
          "meta":           { "app": ..., "version": ..., "generated_at": ... },
          "system":         {...},
          "storage":        {..., "severity": ...},
          "network":        {..., "severity": ...},
          "packages":       {..., "severity": ...},
          "python":         {..., "severity": ...},
          "node":           {..., "severity": ...},
          "git":            {..., "severity": ...},
          "health_score":   { "score": ..., "max_score": ..., "status": ...,
                               "categories": [...], "recommendations": [...] }
        }
    """
    return {
        "meta": {
            "app": APP_NAME,
            "version": APP_VERSION,
            "generated_at": generated_at,
        },
        "system": info,
        "storage": {
            **storage,
            "severity": storage_severity(storage),
        },
        "network": {
            **network,
            "severity": network_severity(network),
        },
        "packages": {
            **packages,
            "severity": package_severity(packages),
        },
        "python": {
            **python_report,
            "severity": python_severity(python_report),
        },
        "node": {
            **node_report,
            "severity": node_severity(node_report),
        },
        "git": {
            **git_report,
            "severity": git_severity(git_report),
        },
        "health_score": {
            "score": score["score"],
            "max_score": score["max_score"],
            "status": score["status"],
            "categories": list(score["categories"]),
            "recommendations": list(score["recommendations"]),
        },
    }


__all__ = ["build_json_payload"]
