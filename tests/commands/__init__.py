"""End-to-end tests for the GhostDoctor CLI.

Each module here drives the Typer application through
``typer.testing.CliRunner`` so the test exercises the full parsing,
flag-handling, and rendering pipeline -- not just the inner helper
functions.
"""
