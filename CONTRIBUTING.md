# Contributing to GhostDoctor

Thanks for your interest in contributing! GhostDoctor is a small project and
every contribution matters — bug reports, doc fixes, new checks, and new
repairs are all welcome.

## Development setup

1. Clone the repository.
2. Create a virtual environment and install the package in editable mode
   with the development extras:

   ```bash
   python -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -e .
   pip install -r requirements-dev.txt
   pip install pre-commit
   pre-commit install
   ```

3. Run the test suite to confirm everything works:

   ```bash
   pytest
   ```

## Code style

- Format with **Black** (line length 88).
- Sort imports with **isort** (`--profile black`).
- Lint with **Ruff** (`ruff check src tests`).
- All public functions must include type hints.
- All public modules must include a module-level docstring.

## Workflow

1. Fork the repository.
2. Create a topic branch (`git checkout -b fix/something`).
3. Write code, add tests, run `pytest`.
4. Run `pre-commit run --all-files` and fix any reported issues.
5. Push the branch and open a pull request describing the change.

## Commit messages

- Use the imperative mood ("Add package checker", not "Added package checker").
- Keep the subject line under 70 characters.
- Reference issues with `#123` when applicable.

## Adding a new health check

1. Create `src/ghostdoctor/checks/<name>.py`.
2. Define a `<Name>Report(TypedDict)` with all display fields as strings.
3. Implement `collect_<name>_info() -> <Name>Report`.
4. Implement `<name>_severity(report) -> str` returning one of
   `ok | warning | critical | unknown`.
5. Re-export everything from `src/ghostdoctor/checks/__init__.py`.
6. Register the new check in `commands/check.py` and `reports/generator.py`.
7. Add tests under `tests/checks/test_<name>.py` (mirror the source layout).
8. Add a weight for the new category to `utils/health_score.WEIGHTS`.

## Adding a new repair

1. Add a new branch to `repair/fixer._build_plan()`.
2. Decide between `kind="command"` (subprocess is invoked) and
   `kind="suggestion"` (the command is printed for the user to paste).
3. Update the summary / tests accordingly.
4. Default the `Proceed?` prompt to `False`.

## Reporting issues

Open an issue on GitHub with:
- A clear title and description.
- Steps to reproduce (the exact `ghostdoctor` command, the OS, Python version).
- Relevant log lines from `ghostdoctor logs`.

## License

By contributing, you agree that your contributions will be licensed under the
MIT License (see `LICENSE`).