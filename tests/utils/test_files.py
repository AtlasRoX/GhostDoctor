"""Tests for ``utils/files.py`` — pure formatter functions."""

from __future__ import annotations

import pytest

from ghostdoctor.utils.files import format_bytes, format_percent


# ---------------------------------------------------------------------------
# format_bytes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value, expected",
    [
        (0, "0 B"),
        (512, "512 B"),
        (1023, "1023 B"),
        (1024, "1.0 KB"),
        (1536, "1.5 KB"),
        (1024 * 1024, "1.0 MB"),
        (1024 * 1024 * 1024, "1.0 GB"),
        (1024**4, "1.0 TB"),
        (1024**5, "1.0 PB"),
        (1024**6, "1024.0 PB"),  # out-of-range; scales by PB
    ],
)
def test_format_bytes_valid(value: int, expected: str) -> None:
    assert format_bytes(value) == expected


@pytest.mark.parametrize("value", [-1, -1024, -1024 * 1024])
def test_format_bytes_negative_falls_back_to_unknown(value: int) -> None:
    assert format_bytes(value) == "Unknown"


def test_format_bytes_non_numeric() -> None:
    # The function intentionally accepts only int / float.
    assert format_bytes("not a number") == "Unknown"  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# format_percent
# ---------------------------------------------------------------------------


def test_format_percent_normal() -> None:
    assert format_percent(25, 100) == "25%"


def test_format_percent_rounds() -> None:
    # 1/3 = 33.33... rounds to 33.
    assert format_percent(1, 3) == "33%"


def test_format_percent_zero_denominator() -> None:
    assert format_percent(10, 0) == "Unknown"


def test_format_percent_negative_denominator() -> None:
    # Negative denominator should also be treated as invalid (defensive).
    assert format_percent(10, -5) == "Unknown"


def test_format_percent_string_inputs() -> None:
    # Defensive: numeric strings work; non-numeric strings don't.
    assert format_percent("50", "100") == "50%"
    assert format_percent("a", "b") == "Unknown"  # type: ignore[arg-type]
