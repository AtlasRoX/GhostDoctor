# Changelog

All notable changes to GhostDoctor are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-07-12

The first public release of GhostDoctor — a lightweight health-check CLI for
Termux and any other POSIX / Windows / macOS terminal.

### Added
- Health checks: System, Storage, Network, Packages, Python, Node, Git.
- Aggregated 0–100 health score with status thresholds (Excellent / Good / Fair / Poor).
- Interactive `fix` command with six safe, opt-in repairs gated behind `Proceed? (y/N)`.
- Markdown + JSON report generation via `report`.
- Persistent runtime settings (`config show / reset / path`) with corruption recovery.
- Daily-rotating log files with a `logs` viewer for the last 20 entries.
- Pytest suite covering every checker, the scoring engine, the settings loader, and the recommendation helpers (165 tests).
- Modern src-layout packaging (`pip install ghostdoctor`, `pipx install ghostdoctor`).
- GitHub Actions CI (lint + matrix tests + build).
- Pre-commit configuration (Ruff, Black, isort).

### Changed
- None (initial release).

### Removed (production-review cleanup)
- Duplicate `_executable_path` helpers from `checks/{git,node,packages}.py` (now a single shared `utils.process.executable_path`).
- Duplicate `print_banner` from `utils.console` (kept `utils.ui.app_banner` as the single implementation).
- Unused `*_app: typer.Typer` dead code from `commands/{check,doctor,fix,logs,report}.py`.
- Dead `src/ghostdoctor/constants.py` (no callers).
- Pointless umbrella re-export facade in `src/ghostdoctor/utils/__init__.py`.
- Private `_recommendations` helpers from `commands/check.py`; they now live as public `utils.recommendations.recommendations_for_*` functions so the report module no longer reaches across package boundaries.
- Internal `_run_command` helper in `checks/system.py` (now uses the shared `utils.process.run_command`).

### Fixed
- None (initial release).

### Security
- All subprocess calls go through `utils.process.run_command`; `shell=True` is never used.
- All health checks are read-only; the only state-mutating repair (`termux-setup-storage`) is gated behind explicit user confirmation.