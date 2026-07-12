"""Tests for ``utils/health_score.py`` — scoring engine."""

from __future__ import annotations

import pytest

from ghostdoctor.utils.health_score import (
    STATUS_EXCELLENT,
    STATUS_FAIR,
    STATUS_GOOD,
    STATUS_POOR,
    CategoryInput,
    WEIGHTS,
    calculate_health_score,
    status_for_score,
)


# ---------------------------------------------------------------------------
# status_for_score — boundary conditions
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "score, expected",
    [
        (100, STATUS_EXCELLENT),
        (95, STATUS_EXCELLENT),
        (90, STATUS_EXCELLENT),  # lower boundary inclusive
        (89, STATUS_GOOD),
        (75, STATUS_GOOD),  # lower boundary inclusive
        (74, STATUS_FAIR),
        (50, STATUS_FAIR),  # lower boundary inclusive
        (49, STATUS_POOR),
        (0, STATUS_POOR),
    ],
)
def test_status_for_score(score: int, expected: str) -> None:
    assert status_for_score(score) == expected


# ---------------------------------------------------------------------------
# calculate_health_score — basic shape
# ---------------------------------------------------------------------------


def _cat(name: str, severity: str = "ok", weight: int | None = None) -> CategoryInput:
    """Build a CategoryInput with sensible defaults."""
    return CategoryInput(
        name=name,
        weight=weight if weight is not None else WEIGHTS[name],
        severity=severity,
        recommendations=[],
    )


def test_calculate_health_score_all_ok_returns_full_marks() -> None:
    categories: list[CategoryInput] = [_cat(name) for name in WEIGHTS]
    result = calculate_health_score(categories)

    assert result["score"] == 100
    assert result["max_score"] == 100
    assert result["status"] == STATUS_EXCELLENT
    assert len(result["categories"]) == len(WEIGHTS)


def test_calculate_health_score_all_critical_drops_to_zero() -> None:
    categories: list[CategoryInput] = [
        _cat(name, severity="critical") for name in WEIGHTS
    ]
    result = calculate_health_score(categories)

    assert result["score"] == 0
    assert result["status"] == STATUS_POOR


def test_calculate_health_score_warning_costs_25_percent() -> None:
    # Only "Network" (weight 20) is warning; rest are ok.
    categories: list[CategoryInput] = [
        _cat("Storage", severity="ok"),
        _cat("Network", severity="warning"),
    ]
    result = calculate_health_score(categories)

    # raw_total = 15 + (20 - round(20*0.25)) = 15 + 15 = 30, out of 35.
    # Normalised to /100: round(30/35 * 100) = 86
    assert result["score"] == 86


def test_calculate_health_score_dedupes_recommendations() -> None:
    categories: list[CategoryInput] = [
        _cat("Network"),
        CategoryInput(
            name="System",
            weight=WEIGHTS["System"],
            severity="warning",
            recommendations=["install x", "install x", "install y"],
        ),
    ]
    result = calculate_health_score(categories)

    # "install x" should appear only once even though it was listed twice.
    assert result["recommendations"].count("install x") == 1
    assert result["recommendations"].count("install y") == 1


def test_calculate_health_score_empty_input() -> None:
    result = calculate_health_score([])

    assert result["score"] == 0
    assert result["max_score"] == 100
    assert result["status"] == STATUS_POOR
    assert result["categories"] == []
    assert result["recommendations"] == []


def test_calculate_health_score_unknown_severity_is_free() -> None:
    # Unknown severity must NOT cost points — we don't know, so don't punish.
    categories: list[CategoryInput] = [
        _cat("Network", severity="unknown"),
    ]
    result = calculate_health_score(categories)

    assert result["score"] == 100
    assert result["status"] == STATUS_EXCELLENT
