"""Tests for ``utils.explanations.explain``."""

from __future__ import annotations

from ghostdoctor.utils.explanations import explain


def test_known_fields_have_explanations() -> None:
    """Spot-check that the most important fields are annotated."""
    assert explain("git", "ssh_key") is not None
    assert explain("git", "user_email") is not None
    assert explain("storage", "free_pct") is not None
    assert explain("network", "latency_ms") is not None
    assert explain("python", "venv_status") is not None
    assert explain("node", "npm_status") is not None
    assert explain("packages", "upgradeable_count") is not None


def test_unknown_check_returns_none() -> None:
    """Asking about a non-existent check returns ``None``."""
    assert explain("nope", "foo") is None


def test_unknown_field_returns_none() -> None:
    """Asking about a missing field on a real check returns ``None``."""
    assert explain("git", "nonexistent_field") is None
    assert explain("storage", "not_a_field") is None


def test_explanations_are_short_strings() -> None:
    """No explanation should be a multi-line essay -- one sentence only."""
    from ghostdoctor.utils.explanations import _EXPLANATIONS

    for check_name, table in _EXPLANATIONS.items():
        for field, note in table.items():
            assert "\n" not in note, f"{check_name}.{field} contains newline"
            assert len(note) > 10, f"{check_name}.{field} is suspiciously short"


def test_explanation_does_not_leak_internal_keys() -> None:
    """The dict keys are the TypedDict field names, not display labels."""
    # ssh_key is an internal key. The human label is also "SSH Key"
    # but the API takes the internal key.
    note = explain("git", "ssh_key")
    assert note is not None
    assert "SSH" in note or "ssh" in note.lower()
