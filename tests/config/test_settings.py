"""Tests for ``config/settings.py`` — settings loader + corruption recovery."""

from __future__ import annotations

import json
from pathlib import Path


from ghostdoctor.config.settings import (
    DEFAULTS,
    config_path,
    load_settings,
    reset_settings,
    save_settings,
)


# ---------------------------------------------------------------------------
# Missing file → defaults written + returned
# ---------------------------------------------------------------------------


def test_missing_file_returns_defaults_and_rewrites(
    isolated_config_dir: Path,
) -> None:
    settings, messages = load_settings()

    assert settings == DEFAULTS
    # The loader should record both the "not found" reason AND that it
    # succeeded in rewriting defaults.
    assert any("not found" in msg for msg in messages)
    assert any("rewrote defaults" in msg for msg in messages)

    # Defaults were persisted.
    assert config_path().is_file()
    assert json.loads(config_path().read_text(encoding="utf-8")) == DEFAULTS


# ---------------------------------------------------------------------------
# Invalid JSON → recovery + rewrite
# ---------------------------------------------------------------------------


def test_corrupt_json_triggers_recovery(isolated_config_dir: Path) -> None:
    cfg: Path = config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text("{this is not valid json", encoding="utf-8")

    settings, messages = load_settings()

    assert settings == DEFAULTS
    assert any("not valid JSON" in msg for msg in messages)
    assert any("rewrote defaults" in msg for msg in messages)


def test_non_object_root_triggers_recovery(isolated_config_dir: Path) -> None:
    cfg: Path = config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps([1, 2, 3]), encoding="utf-8")

    settings, messages = load_settings()

    assert settings == DEFAULTS
    assert any("JSON object" in msg for msg in messages)


# ---------------------------------------------------------------------------
# Partial / invalid fields
# ---------------------------------------------------------------------------


def test_partial_config_fills_missing_with_defaults(
    isolated_config_dir: Path,
) -> None:
    cfg: Path = config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({"show_banner": False}), encoding="utf-8")

    settings, messages = load_settings()

    # show_banner preserved from the file.
    assert settings["show_banner"] is False
    # Other keys fall back to defaults.
    for key in DEFAULTS:
        if key != "show_banner":
            assert settings[key] == DEFAULTS[key]

    # No errors — the loader silently fills missing keys.
    assert messages == []


def test_invalid_field_types_use_defaults(isolated_config_dir: Path) -> None:
    cfg: Path = config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(
        json.dumps(
            {
                "show_banner": "yes",  # not a bool
                "timeout_seconds": 99999,  # out of range
                "report_format": "xml",  # not in enum
            }
        ),
        encoding="utf-8",
    )

    settings, messages = load_settings()

    # Every field coerced to its default.
    assert settings["show_banner"] == DEFAULTS["show_banner"]
    assert settings["timeout_seconds"] == DEFAULTS["timeout_seconds"]
    assert settings["report_format"] == DEFAULTS["report_format"]
    # Each invalid field produced a message.
    assert any("show_banner" in msg for msg in messages)
    assert any("timeout_seconds" in msg for msg in messages)
    assert any("report_format" in msg for msg in messages)
    # And the cleaned file was written back.
    on_disk = json.loads(cfg.read_text(encoding="utf-8"))
    assert on_disk == DEFAULTS


def test_unknown_keys_are_kept_with_warning(isolated_config_dir: Path) -> None:
    cfg: Path = config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(
        json.dumps({"show_banner": False, "experimental_flag": True}),
        encoding="utf-8",
    )

    settings, messages = load_settings()

    assert settings["show_banner"] is False
    assert settings["experimental_flag"] is True
    assert any("experimental_flag" in msg for msg in messages)


# ---------------------------------------------------------------------------
# Clean config → no recovery action
# ---------------------------------------------------------------------------


def test_clean_config_produces_no_messages(isolated_config_dir: Path) -> None:
    cfg: Path = config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(DEFAULTS), encoding="utf-8")

    settings, messages = load_settings()

    assert settings == DEFAULTS
    assert messages == []


# ---------------------------------------------------------------------------
# save_settings
# ---------------------------------------------------------------------------


def test_save_settings_writes_valid_file(isolated_config_dir: Path) -> None:
    err = save_settings(
        {
            "show_banner": False,
            "timeout_seconds": 60,
            "report_format": "json",
        }
    )
    assert err is None

    on_disk = json.loads(config_path().read_text(encoding="utf-8"))
    assert on_disk["show_banner"] is False
    assert on_disk["timeout_seconds"] == 60
    assert on_disk["report_format"] == "json"
    # Missing keys were filled with defaults.
    assert on_disk["color_output"] == DEFAULTS["color_output"]
    assert on_disk["auto_check_updates"] == DEFAULTS["auto_check_updates"]


def test_save_settings_passes_unknown_keys_through(
    isolated_config_dir: Path,
) -> None:
    # Unknown keys are intentionally preserved (kept as-is) so older
    # configs can survive schema growth without losing data.
    err = save_settings(
        {
            "show_banner": False,
            "noise": "ignored",
        }
    )
    assert err is None

    on_disk = json.loads(config_path().read_text(encoding="utf-8"))
    assert on_disk["show_banner"] is False
    assert on_disk["noise"] == "ignored"
    # Default-filled keys are also present.
    assert on_disk["color_output"] == DEFAULTS["color_output"]


def test_save_settings_validates_coercion(isolated_config_dir: Path) -> None:
    # Invalid types get coerced to defaults during save.
    err = save_settings(
        {
            "timeout_seconds": 9999,  # out of range → default
            "report_format": "yaml",  # not in enum → default
        }
    )
    assert err is None

    on_disk = json.loads(config_path().read_text(encoding="utf-8"))
    assert on_disk["timeout_seconds"] == DEFAULTS["timeout_seconds"]
    assert on_disk["report_format"] == DEFAULTS["report_format"]


def test_save_settings_no_changes_returns_none_or_error(
    isolated_config_dir: Path,
) -> None:
    # save_settings with defaults is a no-op and returns None.
    err = save_settings(dict(DEFAULTS))
    assert err is None


# ---------------------------------------------------------------------------
# reset_settings
# ---------------------------------------------------------------------------


def test_reset_settings_overwrites_file(isolated_config_dir: Path) -> None:
    cfg: Path = config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    # Pollute the file first.
    cfg.write_text(
        json.dumps({"show_banner": False, "report_format": "json"}),
        encoding="utf-8",
    )

    defaults, err = reset_settings()

    assert err is None
    assert defaults == DEFAULTS
    on_disk = json.loads(cfg.read_text(encoding="utf-8"))
    assert on_disk == DEFAULTS


# ---------------------------------------------------------------------------
# recover=False disables auto-rewrite
# ---------------------------------------------------------------------------


def test_recover_false_does_not_rewrite(isolated_config_dir: Path) -> None:
    # Don't even create the file -- recover=False should still return
    # defaults but not attempt to write them.
    settings, messages = load_settings(recover=False)
    assert settings == DEFAULTS
    assert not config_path().exists()
    # The "rewrote defaults" message should be absent.
    assert not any("rewrote defaults" in msg for msg in messages)


# ---------------------------------------------------------------------------
# config_path respects the env var
# ---------------------------------------------------------------------------


def test_config_path_under_isolated_dir(isolated_config_dir: Path) -> None:
    path = config_path()
    assert path.parent.parent == isolated_config_dir
    assert path.name == "config.json"
