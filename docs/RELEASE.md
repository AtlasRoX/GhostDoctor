# Release Playbook

How a maintainer cuts a new GhostDoctor release, end to end: version
bump → clean build → TestPyPI smoke test → PyPI upload → GitHub Release.
Follow each section in order; do not skip the TestPyPI step.

---

## 1. Prerequisites

Before you cut a release, make sure you have:

* **Python 3.10 or newer** on your `PATH` (`python --version`).
* **GNU Make** (`make --version`).
* A **GitHub** account with push access to
  `github.com/ghostdoctor/ghostdoctor`.
* A **TestPyPI** account: <https://test.pypi.org/account/register/>.
* A **PyPI** account: <https://pypi.org/account/register/>.
* The build + upload toolchain:

  ```bash
  python -m pip install --upgrade build twine keyring
  ```

* **API tokens** stored in your system keyring (twine reads them
  automatically — never paste tokens into shell history or commit
  them):

  ```bash
  # TestPyPI
  keyring set https://test.pypi.org/legacy/ __token__
  # PyPI (production)
  keyring set https://upload.pypi.org/legacy/ __token__
  ```

  When prompted, paste the token **including** the `pypi-` prefix.

* The `gh` CLI (optional, for GitHub Release): <https://cli.github.com/>.

---

## 2. Pre-release checklist

Run every command; every one must succeed before you tag a release.

```bash
# (a) Working tree is clean — no uncommitted changes.
git status

# (b) You're on main and up to date with origin.
git checkout main
git pull --ff-only origin main

# (c) Lint is clean (matches CI).
make lint

# (d) The full test suite passes.
make test

# (e) CHANGELOG.md has an entry for the new version.
$EDITOR CHANGELOG.md
git add CHANGELOG.md
git commit -m "docs(changelog): add entry for vX.Y.Z"
```

---

## 3. Versioning policy

GhostDoctor follows [Semantic Versioning 2.0.0](https://semver.org/):

| Bump | When |
|---|---|
| **MAJOR** (`1.0.0`) | Breaking change to a public CLI flag, the config file schema, or the on-disk layout (`~/.config/ghostdoctor/`, `~/.cache/ghostdoctor/logs/`). |
| **MINOR** (`0.2.0`) | New backwards-compatible feature (a new check, a new command, a new config option). |
| **PATCH** (`0.1.1`) | Backwards-compatible bug fix or documentation change only. |

The version is declared in two places — keep them in lock-step:

* `pyproject.toml` → `[project] version = "X.Y.Z"`
* `src/ghostdoctor/_app_meta.py` → `APP_VERSION: str = "X.Y.Z"`

(For now they are duplicated by hand. A future part may wire one to
read from the other.)

Commit the version bump:

```bash
git add pyproject.toml src/ghostdoctor/_app_meta.py
git commit -m "chore(release): bump version to X.Y.Z"
```

---

## 4. Tagging the release

We tag with a `v` prefix (`v0.1.0`, not `0.1.0`) so they sort
correctly alongside other refs.

```bash
git tag -s vX.Y.Z -m "Release X.Y.Z"
git push origin vX.Y.Z
```

`-s` asks GPG to sign the tag. If you don't have a signing key yet,
use `-a` for an unsigned tag instead.

---

## 5. Building the distribution

Always build **after** `make clean` so no stale files sneak into the
artifact.

```bash
make clean
make build
```

`make build` runs `python -m build` then `twine check dist/*`. On
success you have two artifacts:

```
dist/
├── ghostdoctor-X.Y.Z-py3-none-any.whl
└── ghostdoctor-X.Y.Z.tar.gz
```

* `.whl` — the **wheel** (binary-ish, pre-built).
* `.tar.gz` — the **source distribution** (text, rebuildable).

`twine check` reports `PASSED` for both. If it reports anything else,
**stop** and read the message — common causes are missing `LICENSE`,
invalid `pyproject.toml`, or an undocumented classifier.

---

## 6. Uploading to TestPyPI

Always upload to **TestPyPI first**. It is a separate database that
mirrors PyPI but is wiped periodically; nothing you upload there can
break the production package.

```bash
make publish-test
```

Behind the scenes this runs:

```bash
twine upload --repository testpypi dist/*
```

Verify on the web:

* Visit <https://test.pypi.org/project/ghostdoctor/>.
* The version, classifiers, README rendering, and project URLs should
  all look correct.
* `pip install --index-url https://test.pypi.org/simple/ \
   --extra-index-url https://pypi.org/simple ghostdoctor==X.Y.Z` from a
  fresh venv and run `ghostdoctor --version`.

If anything looks wrong, **do not** upload to production. Fix it, bump
to a new pre-release version (e.g. `X.Y.Z.dev1`), and repeat from
section 5.

---

## 7. Uploading to PyPI (production)

Once TestPyPI is verified, upload to the real PyPI:

```bash
make publish
```

Behind the scenes this runs:

```bash
twine upload dist/*
```

**Once uploaded, the version is permanent.** You cannot re-upload the
same version; you can only:

* **Yank** it (hides it from `pip install` but leaves it installed for
  those who pinned it).
* **Supersede** it by uploading a higher version (`X.Y.Z+1`).

If `make publish` aborts with a 5-second sleep, that is the safety
delay — press `Ctrl-C` to back out if you need to.

---

## 8. Creating the GitHub Release

The GitHub Release is the public, human-facing announcement: title,
changelog excerpt, and download links to the wheel and sdist.

### Option A — `gh` CLI (recommended)

```bash
# Stage the release notes (extract the new CHANGELOG section into a file).
awk '/^## \[X.Y.Z\]/{flag=1; next} /^## \[/{flag=0} flag' \
    CHANGELOG.md > .github/RELEASE_NOTES_vX.Y.Z.md

gh release create vX.Y.Z \
    dist/ghostdoctor-X.Y.Z-py3-none-any.whl \
    dist/ghostdoctor-X.Y.Z.tar.gz \
    --title "GhostDoctor vX.Y.Z" \
    --notes-file .github/RELEASE_NOTES_vX.Y.Z.md
```

The command:

* Creates the release off the existing `vX.Y.Z` tag.
* Attaches both artifacts (PyPI users who can't or won't `pip install`
  can download them directly).
* Uses the CHANGELOG section as the body.

### Option B — GitHub web UI

1. Visit `https://github.com/ghostdoctor/ghostdoctor/releases/new`.
2. Choose tag `vX.Y.Z` from the dropdown.
3. Set release title to `GhostDoctor vX.Y.Z`.
4. Paste the CHANGELOG section into the description.
5. Drag `dist/ghostdoctor-X.Y.Z-py3-none-any.whl` and
   `dist/ghostdoctor-X.Y.Z.tar.gz` into the assets box.
6. Click **Publish release**.

---

## 9. Verifying the install

From a brand-new shell (or a clean venv), confirm a real user can
install and run the package:

```bash
python -m venv /tmp/ghostdoctor-verify
source /tmp/ghostdoctor-verify/bin/activate   # Windows: ...\Scripts\activate
pip install --upgrade pip
pip install ghostdoctor
ghostdoctor --version
python -m ghostdoctor --version
ghostdoctor check
```

All four commands should succeed. The `check` output will list your
local environment's health score.

---

## 10. Troubleshooting

### `twine` 401 / 403

Your token is missing or wrong.

```bash
# Re-add the token. The exact prompt asks for the token including
# the `pypi-` prefix.
keyring set https://upload.pypi.org/legacy/ __token__
keyring set https://test.pypi.org/legacy/ __token__
```

### `File already exists`

PyPI does not allow re-uploading a version. Either:

* Bump the version (`X.Y.Z` → `X.Y.Z+1`) and re-release, or
* Use the web UI to **yank** the broken release, then publish a new
  one.

### `twine` refuses: missing `LICENSE`

Your sdist does not contain `LICENSE`. Make sure `MANIFEST.in`
includes it (already set up in Part 18) and re-run `make build`.

### README does not render on PyPI

PyPI only accepts **Markdown** (`*.md`), **reStructuredText** (`*.rst`),
or **plain text** for `readme`. The `README.md` we ship is Markdown;
if you renamed it or switched format, set `readme = "README.md"` in
`pyproject.toml` to match.

### `py.typed` not detected by downstream mypy

`py.typed` must sit **inside** `src/ghostdoctor/` (PEP 561) **and**
be declared in `[tool.setuptools.package-data]` in `pyproject.toml`
(both already set up in Part 18). Run `make clean && make build` and
re-inspect `dist/ghostdoctor-X.Y.Z-py3-none-any.whl`.

---

## 11. After the release

* `git pull` (so the tag is visible locally).
* Verify the GitHub Release page lists both artifacts.
* Verify the PyPI project page lists the new version.
* Announce on the project channels (README badge, social media,
  internal chat).
* Open the next milestone on GitHub Issues.

Welcome to the release club.