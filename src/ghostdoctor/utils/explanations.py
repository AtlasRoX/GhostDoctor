"""Per-field one-line "what this means" explanations.

The :func:`explain` function is wired into ``commands/check.py`` via the
``--explain`` flag. When the flag is set, every value row in every
section gets a dim one-line annotation underneath it.

The dictionary is keyed by **check name** (the same keys used by the
``_STORAGE_LABELS`` / ``_GIT_LABELS`` / ... maps in
``commands/check.py``). Inside each check dict, the key is the
internal TypedDict field name and the value is the human-friendly
explanation.

We deliberately keep the explanation text short (one sentence) so it
fits in the panel without reflowing.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Per-check field explanations.
# ---------------------------------------------------------------------------


_STORAGE: dict[str, str] = {
    "total_space": "Total size of the storage volume in human-readable units.",
    "used": "Space currently consumed by files.",
    "free": "Space still available for new files.",
    "usage": "Percentage of storage currently in use.",
    "free_pct": (
        "Percentage of disk currently free. Below 10% is low; below 5% is critical."
    ),
    "termux_storage_permission": (
        "Whether Termux has been granted access to /storage/emulated/0 via "
        "`termux-setup-storage`."
    ),
}

_NETWORK: dict[str, str] = {
    "internet": (
        "Whether the device can reach the public internet. "
        "`Available` = reachable; `Unavailable` = offline."
    ),
    "dns": (
        "Whether DNS name resolution works. `Available` = hostnames resolve; "
        "`Unavailable` = no working resolver."
    ),
    "latency_ms": (
        "Round-trip time to the GhostDoctor probe host, in milliseconds. "
        "Lower is better; very high values indicate a slow link."
    ),
    "status": ("Overall network state derived from internet + DNS + latency."),
}

_PACKAGES: dict[str, str] = {
    "pkg_status": "Whether the Termux `pkg` package manager is installed.",
    "pkg_path": "Filesystem path to the `pkg` binary.",
    "apt_status": "Whether `apt` is installed (used inside Termux-Proot).",
    "apt_path": "Filesystem path to the `apt` binary.",
    "installed_count": ("Number of packages currently installed on the system."),
    "upgradeable_count": (
        "Number of installed packages that have a newer version available. "
        "Run `pkg upgrade` to apply them."
    ),
}

_PYTHON: dict[str, str] = {
    "python_status": "Whether a working Python interpreter is on PATH.",
    "version": "Reported Python version, e.g. `3.12.4`.",
    "executable": "Absolute path to the Python binary.",
    "pip_status": "Whether `pip` is installed for the active Python.",
    "pip_version": "Reported pip version.",
    "venv_status": (
        "Whether the Python environment is isolated (venv/conda) "
        "or a system-wide install."
    ),
    "virtual_env": "Path of the active virtual environment, if any.",
    "site_packages": ("Path where third-party packages are installed."),
    "architecture": (
        "CPU architecture the Python binary was built for (e.g. `aarch64`, `x86_64`)."
    ),
}

_NODE: dict[str, str] = {
    "node_status": "Whether the Node.js runtime is installed.",
    "node_path": "Absolute path to the `node` binary.",
    "node_version": "Reported Node.js version.",
    "npm_status": "Whether the npm package manager is installed.",
    "npm_path": "Absolute path to the `npm` binary.",
    "npm_version": "Reported npm version.",
    "npx_status": "Whether `npx` (the package runner) is installed.",
    "npx_path": "Absolute path to the `npx` binary.",
    "npx_version": "Reported npx version.",
    "pnpm_status": "Whether the pnpm package manager is installed.",
    "pnpm_path": "Absolute path to the `pnpm` binary.",
    "pnpm_version": "Reported pnpm version.",
    "yarn_status": "Whether the yarn package manager is installed.",
    "yarn_path": "Absolute path to the `yarn` binary.",
    "yarn_version": "Reported yarn version.",
    "bun_status": "Whether the Bun runtime is installed.",
    "bun_path": "Absolute path to the `bun` binary.",
    "bun_version": "Reported Bun version.",
}

_GIT: dict[str, str] = {
    "git_status": "Whether the `git` CLI is installed.",
    "version": "Reported git version.",
    "executable": "Absolute path to the `git` binary.",
    "user_name": (
        "Your globally-configured git `user.name`. Required to commit; "
        'set with `git config --global user.name "Your Name"`.'
    ),
    "user_email": (
        "Your globally-configured git `user.email`. Required to commit; "
        'set with `git config --global user.email "you@example.com"`.'
    ),
    "ssh_key": (
        "Public SSH key on disk (used to authenticate to GitHub / GitLab "
        "over SSH). `Not Found` means no key was discovered in ~/.ssh."
    ),
    "global_config": (
        "Whether a `~/.gitconfig` file exists. Holds your global git "
        "settings; safe to delete to reset git."
    ),
}

_SYSTEM: dict[str, str] = {
    "platform": "Operating system family (`Linux`, `Darwin`, `Windows`).",
    "system": ("Kernel / system name as reported by the OS (e.g. `Linux`, `Darwin`)."),
    "release": (
        "OS release string (kernel version on Linux, macOS version on Darwin)."
    ),
    "version": "Full OS version string.",
    "machine": "Hardware type / CPU architecture.",
    "python_version": "Python version the GhostDoctor process is running on.",
    "hostname": "Network hostname of the device.",
    "username": "Current OS username.",
    "termux": "Whether GhostDoctor is running inside Termux on Android.",
    "android": "Whether the underlying OS is Android.",
    "uptime": "How long the device has been up since last boot.",
}


# ---------------------------------------------------------------------------
# Public registry and lookup function.
# ---------------------------------------------------------------------------


_EXPLANATIONS: dict[str, dict[str, str]] = {
    "storage": _STORAGE,
    "network": _NETWORK,
    "packages": _PACKAGES,
    "python": _PYTHON,
    "node": _NODE,
    "git": _GIT,
    "system": _SYSTEM,
}


def explain(check_name: str, field: str) -> str | None:
    """Return the one-line explanation for ``field`` in ``check_name``.

    Returns ``None`` if either the check or the field has no entry, so
    callers can simply ``if note: shown = f"{shown}\\n[dim]{note}[/dim]"``
    without worrying about KeyError.
    """
    table: dict[str, str] | None = _EXPLANATIONS.get(check_name)
    if table is None:
        return None
    return table.get(field)


__all__ = ["explain"]
