"""Entry point for ``python -m ghostdoctor``.

Forwards to the same Typer application exposed as the ``ghostdoctor``
console script by ``pyproject.toml``. Both invocations resolve to the
identical ``app`` object so behaviour is identical regardless of how
the user runs the program.
"""

from __future__ import annotations

from ghostdoctor.cli import app

if __name__ == "__main__":
    app()
