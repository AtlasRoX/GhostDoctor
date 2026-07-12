"""Node.js Environment health check.

Inspects the Node.js toolchain: ``node``, ``npm``, ``npx`` (required
JavaScript tools) and ``pnpm``, ``yarn``, ``bun`` (optional package
managers / runtimes). Read-only -- never installs anything.

All subprocesses go through ``utils.process.run_command`` so there is
no duplicated command-execution logic. Never prints.
"""

from __future__ import annotations

from typing import Final, TypedDict

from ghostdoctor.utils.process import (
    CommandResult,
    command_exists,
    executable_path,
    run_command,
)

# Sentinel value used for any field whose probe failed.
UNKNOWN: str = "Unknown"

# Tools grouped by whether their absence is critical or merely advisory.
_CORE_TOOLS: Final[tuple[str, ...]] = ("node", "npm", "npx")
_OPTIONAL_TOOLS: Final[tuple[str, ...]] = ("pnpm", "yarn", "bun")

# Short timeout for ``--version`` calls.
_VERSION_TIMEOUT_S: Final[float] = 3.0


# ---------------------------------------------------------------------------
# Typed return value.
# ---------------------------------------------------------------------------


class NodeReport(TypedDict):
    """Typed return value of ``collect_node_info``.

    Each tool has a ``<tool>_status`` field (``"Available"`` or
    ``"Missing"``), a ``<tool>_path`` and a ``<tool>_version``.
    Advisory messages live in ``warnings``.
    """

    # Required tools.
    node_status: str
    node_path: str
    node_version: str
    npm_status: str
    npm_path: str
    npm_version: str
    npx_status: str
    npx_path: str
    npx_version: str
    # Optional tools.
    pnpm_status: str
    pnpm_path: str
    pnpm_version: str
    yarn_status: str
    yarn_path: str
    yarn_version: str
    bun_status: str
    bun_path: str
    bun_version: str
    warnings: list[str]


# ---------------------------------------------------------------------------
# Probe helpers.
# ---------------------------------------------------------------------------


def _clean_version(raw: str) -> str:
    """Strip ``v``/``V`` prefix and surrounding whitespace from version output.

    Returns the bare version (``22.16.0`` instead of ``v22.16.0``) so
    every tool renders in the same style.
    """
    value: str = raw.strip().lstrip("v").lstrip("V").strip()
    return value or UNKNOWN


def _version_of(name: str) -> str:
    """Return the parsed version of ``name`` or ``UNKNOWN``.

    Uses ``utils.process.run_command`` so timeouts and missing
    binaries are handled uniformly. The output of every supported
    tool on ``--version`` is a single line containing a ``v?N.N.N``
    token -- we keep the first whitespace-delimited token and strip
    the leading ``v``.
    """
    result: CommandResult = run_command([name, "--version"], timeout=_VERSION_TIMEOUT_S)
    if not result.ok:
        return UNKNOWN
    if not result.stdout:
        return UNKNOWN
    first_line: str = result.stdout.splitlines()[0] if result.stdout else ""
    first_token: str = first_line.split()[0] if first_line.split() else ""
    return _clean_version(first_token)


# ---------------------------------------------------------------------------
# Per-tool probes. Combine existence + path + version in one record.
# ---------------------------------------------------------------------------


def _probe_required(name: str) -> tuple[str, str, str]:
    """Probe a required Node.js tool.

    Returns ``(status, path, version)``. ``status`` is ``"Missing"``
    when the binary is not on PATH or does not respond.
    """
    if not command_exists(name):
        return "Missing", UNKNOWN, UNKNOWN
    path: str = executable_path(name)
    version: str = _version_of(name)
    if version == UNKNOWN:
        return "Missing", path, UNKNOWN
    return "Available", path, version


def _probe_optional(name: str) -> tuple[str, str, str]:
    """Probe an optional Node.js tool.

    Same shape as ``_probe_required``; never raises and never warns.
    Optional tools simply return ``"Missing"`` when absent.
    """
    return _probe_required(name)


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------


def collect_node_info() -> NodeReport:
    """Collect every Node.js probe and return a ``NodeReport``.

    Missing core tools (``node``, ``npm``, ``npx``) produce a critical
    warning so the user knows their toolchain is broken. Optional
    tools (``pnpm``, ``yarn``, ``bun``) produce only ``"Missing"``
    rows, with no warnings, because their absence is normal.
    """
    warnings: list[str] = []

    node_status, node_path, node_version = _probe_required("node")
    npm_status, npm_path, npm_version = _probe_required("npm")
    npx_status, npx_path, npx_version = _probe_required("npx")
    pnpm_status, pnpm_path, pnpm_version = _probe_optional("pnpm")
    yarn_status, yarn_path, yarn_version = _probe_optional("yarn")
    bun_status, bun_path, bun_version = _probe_optional("bun")

    if node_status == "Missing":
        warnings.append("node is not available; JavaScript tooling will not work.")
    if node_status == "Available" and npm_status == "Missing":
        warnings.append("node is installed but npm is missing.")
    if node_status == "Available" and npx_status == "Missing":
        warnings.append("node is installed but npx is missing.")

    return NodeReport(
        node_status=node_status,
        node_path=node_path,
        node_version=node_version,
        npm_status=npm_status,
        npm_path=npm_path,
        npm_version=npm_version,
        npx_status=npx_status,
        npx_path=npx_path,
        npx_version=npx_version,
        pnpm_status=pnpm_status,
        pnpm_path=pnpm_path,
        pnpm_version=pnpm_version,
        yarn_status=yarn_status,
        yarn_path=yarn_path,
        yarn_version=yarn_version,
        bun_status=bun_status,
        bun_path=bun_path,
        bun_version=bun_version,
        warnings=warnings,
    )


def node_severity(report: NodeReport) -> str:
    """Return the worst severity implied by ``report``.

    ``'critical'`` when ``node`` itself is missing; ``'warning'`` when
    ``node`` is present but ``npm`` or ``npx`` are missing; ``'ok'``
    otherwise. Missing optional tools never affect severity.
    """
    if report["node_status"] == "Missing":
        return "critical"
    if report["npm_status"] == "Missing" or report["npx_status"] == "Missing":
        return "warning"
    return "ok"


__all__ = [
    "UNKNOWN",
    "NodeReport",
    "collect_node_info",
    "node_severity",
]  # fmt: skip
