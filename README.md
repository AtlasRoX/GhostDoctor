# GhostDoctor

[![CI](https://github.com/ghostdoctor/ghostdoctor/actions/workflows/ci.yml/badge.svg)](https://github.com/ghostdoctor/ghostdoctor/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A lightweight, fast, and modular health-check utility for Termux (and any
other POSIX, macOS, or Windows terminal).

GhostDoctor inspects the health of your development environment — system,
storage, network, packages, Python, Node, Git — and reports the results in a
clean, colorful terminal interface. It is designed to feel like a
professional Linux CLI tool, similar to `git`, `uv`, or `fastfetch`.

## Features

- **Seven health checks** — System, Storage, Network, Packages (pkg/apt),
  Python, Node, Git.
- **Aggregated health score** — every category contributes to a 0–100 score
  with Excellent / Good / Fair / Poor thresholds.
- **Interactive repairs** — `ghostdoctor fix` walks through six safe,
  opt-in repairs, each gated behind a `Proceed? (y/N)` confirmation.
  Only one (`termux-setup-storage`) mutates state; the rest print
  copy-pasteable commands.
- **Markdown + JSON reports** — `ghostdoctor report` writes a portable
  summary that can be diffed, archived, or shared.
- **Persistent settings** — `ghostdoctor config` manages five runtime
  knobs (banner, colors, timeouts, report format, update checks).
- **Daily-rotating logs** — `ghostdoctor logs` shows the last 20 entries
  from `~/.cache/ghostdoctor/logs/`.
- **Respects the user** — no automatic system changes, no `shell=True`,
  every check is read-only.
- **Modern Python packaging** — installable with `pip` or `pipx`.

## Installation

### With `pipx` (recommended for CLI tools)

```bash
pipx install ghostdoctor
ghostdoctor --version
```

### With `pip`

```bash
pip install ghostdoctor
ghostdoctor --version
```

### From source (development)

```bash
git clone https://github.com/ghostdoctor/ghostdoctor.git
cd ghostdoctor
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
pip install -r requirements-dev.txt
```

## Usage

```bash
# Inspect every category and print the health score.
ghostdoctor check

# Interactively fix the issues surfaced by the checks.
ghostdoctor fix

# Generate markdown + JSON reports in the current directory.
ghostdoctor report

# Show / reset / locate the configuration file.
ghostdoctor config show
ghostdoctor config path
ghostdoctor config reset

# View the last 20 log lines.
ghostdoctor logs

# Print the banner + version without running any check.
ghostdoctor
```

Every command accepts `--help` for the full option list.

## Screenshots

<!-- TODO: add terminal screenshots -->

## Contributing

We welcome bug reports, documentation improvements, and new health checks.
See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow, code style, and
how to add a new checker or repair.

All participation is governed by our
[Code of Conduct](CODE_OF_CONDUCT.md). For security issues, please read
[SECURITY.md](SECURITY.md) — **do not file public issues for security
problems**.

## Project layout

```
ghostdoctor/
├── pyproject.toml            # Build / metadata / entry point
├── README.md                 # This file
├── LICENSE                   # MIT
├── CHANGELOG.md              # Release history
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── MANIFEST.in
├── .gitignore
├── .pre-commit-config.yaml
├── pytest.ini
├── requirements.txt
├── requirements-dev.txt
├── .github/
│   └── workflows/ci.yml      # Lint + matrix tests + build
├── docs/                     # Long-form documentation
├── src/ghostdoctor/          # Installable package
│   ├── __init__.py           # Version re-export
│   ├── __main__.py           # `python -m ghostdoctor`
│   ├── cli.py                # Typer entry point
│   ├── _app_meta.py
│   ├── checks/               # Read-only health probes
│   ├── commands/             # CLI subcommands
│   ├── config/               # Runtime settings
│   ├── repair/               # Interactive fixes
│   ├── reports/              # Report generators
│   └── utils/                # Shared helpers
└── tests/                    # Pytest suite (mirrors src/)
```

## License

MIT — see [LICENSE](LICENSE) for the full text.