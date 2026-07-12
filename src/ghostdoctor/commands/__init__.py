"""CLI command registry.

Each command lives in its own module under this package. `main.py` imports
the individual modules (e.g. `from commands import check`) and registers
their `run` function as a Typer subcommand.
"""
