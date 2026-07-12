"""GhostDoctor — a lightweight health-check utility for Termux.

Public surface:

    from ghostdoctor import APP_NAME, __version__

The CLI itself is exposed as the ``app`` symbol from
:mod:`ghostdoctor.cli` and is registered as the ``ghostdoctor``
console script by ``pyproject.toml``.
"""

from __future__ import annotations

from ghostdoctor._app_meta import APP_AUTHOR, APP_DESCRIPTION, APP_NAME, APP_VERSION

__version__: str = APP_VERSION
__all__: list[str] = [
    "APP_AUTHOR",
    "APP_DESCRIPTION",
    "APP_NAME",
    "APP_VERSION",
    "__version__",
]
