"""Runtime configuration package for GhostDoctor.

Provides the user-tunable settings (``show_banner``, ``color_output``,
``timeout_seconds``, ``report_format``, ``auto_check_updates``) and
the load / save / reset helpers around them.

Public surface (re-exported for convenience):

    from config import (
        Settings, DEFAULTS, FIELD_DESCRIPTIONS, FIELD_TYPES,
        config_path, load_settings, save_settings, reset_settings,
    )
"""

from ghostdoctor.config.settings import (
    DEFAULTS,
    FIELD_DESCRIPTIONS,
    FIELD_TYPES,
    Settings,
    config_path,
    load_settings,
    reset_settings,
    save_settings,
)

__all__ = [
    "DEFAULTS",
    "FIELD_DESCRIPTIONS",
    "FIELD_TYPES",
    "Settings",
    "config_path",
    "load_settings",
    "reset_settings",
    "save_settings",
]
