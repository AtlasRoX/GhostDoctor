"""Repair module for GhostDoctor.

Provides safe, opt-in fixes for issues surfaced by the health checks.
Repair logic lives completely outside ``checks/`` -- this module
collects reports, builds a repair plan, and (after explicit user
confirmation) applies each fix one at a time.

The public surface is small and lives in ``repair.fixer``:

    from repair import run_repair_plan, RepairAction, RepairSummary
"""

from ghostdoctor.repair.fixer import (
    RepairAction,
    RepairOutcome,
    RepairSummary,
    run_repair_plan,
)

__all__ = [
    "RepairAction",
    "RepairOutcome",
    "RepairSummary",
    "run_repair_plan",
]
