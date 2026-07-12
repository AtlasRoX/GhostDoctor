"""Health Score engine.

Combines the per-check severity results into a single 0-100 score,
overall status label, and a list of recommendations. The scoring
logic is intentionally decoupled from Rich: every public function
returns plain data (TypedDicts / strings) so this module can be
unit-tested without a terminal.

Penalty policy
--------------
Each category has a fixed weight that sums to 100. The category's
*severity* decides how much weight is lost:

    ok        -> no penalty
    warning   -> -25% of the category weight
    critical  -> -100% of the category weight
    unknown   -> no penalty (we don't know; don't punish)

This matches the spec examples::

    No internet        (Network,  critical)  -20
    No Python          (Python,   critical)  -15
    No pkg             (Packages, critical)  -15
    Low storage        (Storage,  warning)   ~ -4  (rounded)
    Missing Git email  (Git,      warning)   ~ -2  (rounded)
"""

from __future__ import annotations

from typing import Final, NotRequired, TypedDict

# Sentinel for "we don't know the severity" without confusing it with the
# render-time UNKNOWN string.
SEVERITY_OK: Final[str] = "ok"
SEVERITY_WARNING: Final[str] = "warning"
SEVERITY_CRITICAL: Final[str] = "critical"
SEVERITY_UNKNOWN: Final[str] = "unknown"

# Status labels the CLI prints under the score.
STATUS_EXCELLENT: Final[str] = "Excellent"
STATUS_GOOD: Final[str] = "Good"
STATUS_FAIR: Final[str] = "Fair"
STATUS_POOR: Final[str] = "Poor"

# Score thresholds (inclusive lower bound, exclusive upper bound).
_THRESHOLD_EXCELLENT: Final[int] = 90  # >= 90 -> Excellent
_THRESHOLD_GOOD: Final[int] = 75  # >= 75 -> Good
_THRESHOLD_FAIR: Final[int] = 50  # >= 50 -> Fair
# < 50  -> Poor


# ---------------------------------------------------------------------------
# Typed return values.
# ---------------------------------------------------------------------------


class CategoryInput(TypedDict):
    """Input passed to the scorer for one category."""

    name: str  # "System", "Storage", ...
    weight: int  # 0..100
    severity: str  # SEVERITY_OK / _WARNING / _CRITICAL / _UNKNOWN
    recommendations: list[str]  # human-readable fix suggestions
    skipped: NotRequired[
        bool
    ]  # True when the user opted out of measuring this category


class CategoryScore(TypedDict):
    """The scorer's per-category contribution."""

    name: str
    weight: int
    severity: str
    earned: int  # points awarded (weight - penalty)
    penalty: int  # points lost
    recommendations: list[str]
    skipped: NotRequired[
        bool
    ]  # True when the user opted out of measuring this category


class HealthScore(TypedDict):
    """The full result of ``calculate_health_score``."""

    score: int  # 0..100
    max_score: int  # always 100 when weights sum to 100
    status: str  # STATUS_* label
    categories: list[CategoryScore]
    recommendations: list[str]  # union of every category's recommendations


# ---------------------------------------------------------------------------
# Weights for every category. Sum = 100.
# ---------------------------------------------------------------------------


WEIGHTS: Final[dict[str, int]] = {
    "System": 15,
    "Storage": 15,
    "Network": 20,
    "Packages": 15,
    "Python": 15,
    "Node": 10,
    "Git": 10,
}

# How much of the category weight is lost at each severity level.
_PENALTY_BY_SEVERITY: Final[dict[str, float]] = {
    SEVERITY_OK: 0.0,
    SEVERITY_WARNING: 0.25,
    SEVERITY_CRITICAL: 1.0,
    SEVERITY_UNKNOWN: 0.0,
}


# ---------------------------------------------------------------------------
# Pure scoring helpers.
# ---------------------------------------------------------------------------


def status_for_score(score: int) -> str:
    """Map a numeric score to its status label.

    Boundaries (inclusive lower bound):
        90+   Excellent
        75-89 Good
        50-74 Fair
        < 50  Poor
    """
    if score >= _THRESHOLD_EXCELLENT:
        return STATUS_EXCELLENT
    if score >= _THRESHOLD_GOOD:
        return STATUS_GOOD
    if score >= _THRESHOLD_FAIR:
        return STATUS_FAIR
    return STATUS_POOR


def _penalty_for(severity: str) -> float:
    """Return the penalty fraction (0.0..1.0) for ``severity``."""
    return _PENALTY_BY_SEVERITY.get(severity, 0.0)


def _score_category(
    name: str,
    weight: int,
    severity: str,
    recommendations: list[str],
    *,
    skipped: bool = False,
) -> CategoryScore:
    """Compute one ``CategoryScore`` from its inputs.

    Penalty is rounded to the nearest integer so the per-category
    earned / lost numbers are easy to read. When ``skipped`` is True
    the weight is zeroed (so the category cannot earn or lose points)
    but the severity is left as ``"unknown"`` for the UI to render
    a neutral marker.
    """
    effective_weight: int = 0 if skipped else weight
    penalty_fraction: float = _penalty_for(severity)
    penalty: int = round(effective_weight * penalty_fraction)
    earned: int = max(0, effective_weight - penalty)
    return CategoryScore(
        name=name,
        weight=weight,
        severity=severity,
        earned=earned,
        penalty=penalty,
        recommendations=list(recommendations),
        skipped=skipped,
    )


def _total_weight(categories: list[CategoryInput]) -> int:
    """Sum the weights of every input category."""
    return sum(int(cat["weight"]) for cat in categories)


def _normalize_to_100(
    categories: list[CategoryScore], raw_total: int, raw_max: int
) -> int:
    """Scale ``raw_total`` so the final score is reported out of 100.

    If the categories' weights sum to exactly 100 (the default case) this
    is a no-op. When callers add or remove categories later, the score
    still comes out as a percentage.
    """
    if raw_max <= 0:
        return 0
    scaled: float = (raw_total / raw_max) * 100.0
    return max(0, min(100, round(scaled)))


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------


def calculate_health_score(categories: list[CategoryInput]) -> HealthScore:
    """Compute the overall health score from every ``CategoryInput``.

    The result is a typed dict with the numeric ``score``, its
    ``status`` label, the per-category breakdown, and a flat
    ``recommendations`` list (deduplicated, in input order).
    """
    if not categories:
        # Empty input -- produce a deterministic, neutral result.
        return HealthScore(
            score=0,
            max_score=100,
            status=status_for_score(0),
            categories=[],
            recommendations=[],
        )

    raw_max: int = _total_weight(categories)
    raw_total: int = 0
    scored: list[CategoryScore] = []
    seen: set[str] = set()
    recommendations: list[str] = []

    for cat in categories:
        item: CategoryScore = _score_category(
            name=cat["name"],
            weight=int(cat["weight"]),
            severity=cat["severity"],
            recommendations=list(cat["recommendations"]),
            skipped=bool(cat.get("skipped", False)),
        )
        raw_total += item["earned"]
        scored.append(item)
        for rec in item["recommendations"]:
            if rec not in seen:
                seen.add(rec)
                recommendations.append(rec)

    score: int = _normalize_to_100(scored, raw_total, raw_max)

    return HealthScore(
        score=score,
        max_score=100,
        status=status_for_score(score),
        categories=scored,
        recommendations=recommendations,
    )


__all__ = [
    "CategoryInput",
    "CategoryScore",
    "HealthScore",
    "SEVERITY_OK",
    "SEVERITY_WARNING",
    "SEVERITY_CRITICAL",
    "SEVERITY_UNKNOWN",
    "STATUS_EXCELLENT",
    "STATUS_GOOD",
    "STATUS_FAIR",
    "STATUS_POOR",
    "WEIGHTS",
    "calculate_health_score",
    "status_for_score",
]  # fmt: skip
