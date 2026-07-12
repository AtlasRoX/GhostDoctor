# GhostDoctor Makefile
#
# Convenience wrappers around the most common commands. Run `make` (or
# `make help`) to see every target. Targets marked **DESTRUCTIVE** mutate
# outside state (publish to TestPyPI / PyPI) and should never be wired
# into CI.
#
# Usage:
#     make help        # list every target with a description
#     make install     # set up an editable dev environment
#     make test        # run the full pytest suite
#     make lint        # run the same checks CI runs
#     make format      # auto-fix lint + format
#     make build       # produce wheel + sdist in dist/
#     make clean       # delete build / cache artifacts
#     make publish-test   # upload to TestPyPI (**DESTRUCTIVE**)
#     make publish        # upload to PyPI (**DESTRUCTIVE**)

# Use bash so rm -rf / find behave as expected (including Git Bash on Windows).
SHELL := /usr/bin/env bash

# Every target is .PHONY so timestamps never matter.
.PHONY: help install test lint format build clean publish-test publish

# ---------------------------------------------------------------------------
# help — print every target with its `## description` comment.
# ---------------------------------------------------------------------------
help: ## Show this help message.
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n\nTargets:\n"} \
		/^[a-zA-Z_-]+:.*?##/ { printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2 }' \
		$(MAKEFILE_LIST)

# Default target = help so a bare `make` is informative.
.DEFAULT_GOAL := help

# ---------------------------------------------------------------------------
# install — editable install + dev extras.
# Idempotent: re-running on an already-set-up environment is a no-op.
# ---------------------------------------------------------------------------
install: ## Install the package in editable mode + dev extras.
	python -m pip install --upgrade pip
	pip install -e .
	pip install -r requirements-dev.txt

# ---------------------------------------------------------------------------
# test — pytest with the same config CI uses.
# ---------------------------------------------------------------------------
test: ## Run the full pytest suite.
	pytest

# ---------------------------------------------------------------------------
# lint — matches the CI lint job exactly. Fails on any warning.
# ---------------------------------------------------------------------------
lint: ## Run Ruff check + format check (matches CI).
	ruff check src tests
	ruff format --check src tests

# ---------------------------------------------------------------------------
# format — auto-fix what we can.
# ---------------------------------------------------------------------------
format: ## Auto-fix lint and formatting.
	ruff format src tests
	ruff check --fix src tests

# ---------------------------------------------------------------------------
# build — produce wheel + sdist, then validate with twine.
# Output: dist/ghostdoctor-<version>-py3-none-any.whl
#         dist/ghostdoctor-<version>.tar.gz
# ---------------------------------------------------------------------------
build: ## Build wheel + sdist into dist/ and run twine check.
	python -m pip install --upgrade build twine
	python -m build
	twine check dist/*

# ---------------------------------------------------------------------------
# clean — delete every artifact build / cache can produce.
# Idempotent: missing files are silently ignored.
# ---------------------------------------------------------------------------
clean: ## Remove build / cache artifacts.
	rm -rf build/ dist/ .pytest_cache/ .ruff_cache/ .coverage
	rm -rf src/*.egg-info src/**/*.egg-info
	find . -type d -name __pycache__ -not -path '*/.git/*' -exec rm -rf {} +
	find . -type f -name '*.pyc' -not -path '*/.git/*' -delete

# ---------------------------------------------------------------------------
# publish-test — upload to TestPyPI.
#
# **DESTRUCTIVE** — uploads cannot be undone. Only run after `make build`
# and after a successful TestPyPI dry-run. Never wire this into CI.
# ---------------------------------------------------------------------------
publish-test: ## [DESTRUCTIVE] Upload dist/* to TestPyPI.
	@if [ ! -d dist ] || [ -z "$$(ls -A dist 2>/dev/null)" ]; then \
		echo "Error: dist/ is missing or empty. Run 'make build' first." >&2; \
		exit 1; \
	fi
	twine upload --repository testpypi dist/*

# ---------------------------------------------------------------------------
# publish — upload to PyPI (production).
#
# **DESTRUCTIVE** — uploads cannot be undone; the same version cannot
# be re-uploaded. Verify everything on TestPyPI first.
# ---------------------------------------------------------------------------
publish: ## [DESTRUCTIVE] Upload dist/* to PyPI.
	@if [ ! -d dist ] || [ -z "$$(ls -A dist 2>/dev/null)" ]; then \
		echo "Error: dist/ is missing or empty. Run 'make build' first." >&2; \
		exit 1; \
	fi
	@echo "About to upload to PyPI. Press Ctrl-C within 5 seconds to abort."
	@sleep 5
	twine upload dist/*