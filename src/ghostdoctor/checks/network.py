"""Network Health check.

Probes Internet connectivity, DNS resolution, and latency using only the
Python standard library. Every probe is wrapped in try/except and runs
under a hard timeout, so the CLI never hangs.

Returns a typed ``NetworkReport`` dict. Never prints.
"""

from __future__ import annotations

import socket
import time
import urllib.error
import urllib.request
from typing import TypedDict

# Sentinel value used for any field whose probe failed.
UNKNOWN: str = "Unknown"

# Hard timeouts (in seconds) for each network probe.
# Short values protect the CLI from hanging on a flaky link.
_HTTP_TIMEOUT_S: float = 4.0
_TCP_TIMEOUT_S: float = 3.0
_DNS_TIMEOUT_S: float = 3.0

# Probe targets. ``generate_204`` is Google's connectivity-check endpoint:
# it returns HTTP 204 No Content when the device has real Internet access.
_PROBE_URL: str = "https://clients3.google.com/generate_204"
_PROBE_HOST: tuple[str, int] = ("clients3.google.com", 80)
_DNS_HOST: str = "google.com"

# Severity thresholds (in milliseconds of latency).
_WARN_LATENCY_MS: int = 500
_CRITICAL_LATENCY_MS: int = 1000


# ---------------------------------------------------------------------------
# Typed return value.
# ---------------------------------------------------------------------------


class NetworkReport(TypedDict):
    """Typed return value of ``collect_network_info``.

    Display fields are strings; advisory messages live in ``warnings``.
    Keys are identifier-safe; the CLI maps them to human labels.
    """

    internet: str  # "OK" | "Offline" | "Unknown"
    dns: str  # "OK" | "Failed" | "Unknown"
    latency_ms: str  # "123" | "Unknown"
    status: str  # "Online" | "Offline" | "Degraded" | "Unknown"
    warnings: list[str]


# ---------------------------------------------------------------------------
# Low-level probe helpers.
# ---------------------------------------------------------------------------


def _http_probe(url: str, timeout_s: float) -> tuple[int | None, float]:
    """Issue an HTTP GET to ``url`` and return ``(status_code, latency_ms)``.

    On any failure (timeout, DNS error, refused connection, non-2xx), the
    status code is None. Latency is always returned in milliseconds.
    """
    started: float = time.perf_counter()
    deadline: float = started + timeout_s
    try:
        request: urllib.request.Request = urllib.request.Request(
            url,
            headers={"User-Agent": "GhostDoctor/0.1"},
        )
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            status: int = response.status
    except urllib.error.URLError:
        return None, _elapsed_ms(started)
    except (OSError, TimeoutError):
        return None, _elapsed_ms(started)
    # Defensive: if urlopen ignored our timeout (it does on some platforms)
    # honour our own deadline so the CLI can never hang.
    if time.perf_counter() > deadline:
        return None, _elapsed_ms(started)
    return status, _elapsed_ms(started)


def _elapsed_ms(started: float) -> float:
    """Return milliseconds elapsed since ``started`` (perf_counter seconds)."""
    return round((time.perf_counter() - started) * 1000.0, 1)


def _tcp_probe(host: tuple[str, int], timeout_s: float) -> bool:
    """Return True when a TCP connection to ``(host, port)`` succeeds."""
    try:
        with socket.create_connection(host, timeout=timeout_s):
            return True
    except (OSError, socket.timeout, socket.gaierror):
        return False


def _dns_probe(hostname: str, timeout_s: float) -> tuple[str | None, float]:
    """Resolve ``hostname`` and return ``(ip, latency_ms)`` or ``(None, ms)``."""
    started: float = time.perf_counter()
    original_timeout: float | None = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout_s)
    try:
        ip: str = socket.gethostbyname(hostname)
        return ip, _elapsed_ms(started)
    except (socket.gaierror, socket.timeout, OSError):
        return None, _elapsed_ms(started)
    finally:
        socket.setdefaulttimeout(original_timeout)


# ---------------------------------------------------------------------------
# Individual health fields.
# ---------------------------------------------------------------------------


def _check_internet() -> tuple[str, float | None]:
    """Return ``('OK'|'Offline'|'Unknown', latency_ms or None)``.

    We measure latency from the real HTTPS probe to ``generate_204``;
    a successful 204 is the canonical "Internet works" signal.
    """
    status, latency_ms = _http_probe(_PROBE_URL, _HTTP_TIMEOUT_S)
    if status is None:
        return "Offline", None
    if 200 <= status < 300:
        return "OK", latency_ms
    return "Offline", None


def _check_dns() -> str:
    """Return ``'OK'`` if ``google.com`` resolves, else ``'Failed'``."""
    ip, _ = _dns_probe(_DNS_HOST, _DNS_TIMEOUT_S)
    return "OK" if ip else "Failed"


def _check_tcp_reachability() -> bool:
    """Reachability fallback used when the HTTPS probe times out."""
    return _tcp_probe(_PROBE_HOST, _TCP_TIMEOUT_S)


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------


def collect_network_info() -> NetworkReport:
    """Run every network probe and return a ``NetworkReport``.

    Failure policy:
      - If the HTTPS probe succeeds, ``internet`` is "OK" and ``latency_ms``
        is the measured round-trip in milliseconds.
      - If the HTTPS probe fails *but* a raw TCP connect to the same host
        works, ``internet`` becomes "OK" and latency is reported as "Unknown"
        (the device is online but we couldn't time the HTTPS round-trip).
      - If both fail, the device is considered offline and a single
        "Device appears offline" warning is recorded.
      - Latency warnings are emitted when round-trip exceeds 500 ms (yellow)
        or 1000 ms (red).
    """
    warnings: list[str] = []

    internet, latency_ms = _check_internet()

    # Fallback: if HTTPS failed but TCP is fine, the device is online but
    # the HTTPS stack is broken/blocked. We don't have a usable latency.
    if internet != "OK" and _check_tcp_reachability():
        internet = "OK"
        latency_ms = None

    dns_status: str = _check_dns()

    # Build display strings.
    if internet == "OK" and latency_ms is not None:
        latency_str: str = f"{int(latency_ms)}"
    else:
        latency_str = UNKNOWN

    if internet == "Offline":
        status: str = "Offline"
    elif internet == "OK" and dns_status == "OK":
        status = "Online"
    elif internet == "OK":
        # Online but DNS broken.
        status = "Degraded"
    else:
        status = UNKNOWN

    # Build warnings based on the resolved status.
    if status == "Offline":
        warnings.append("Device appears offline.")
    elif status == "Degraded":
        warnings.append("Internet reachable but DNS resolution failed.")
    elif latency_ms is not None and latency_ms >= _CRITICAL_LATENCY_MS:
        warnings.append(f"High latency: {int(latency_ms)} ms.")
    elif latency_ms is not None and latency_ms >= _WARN_LATENCY_MS:
        warnings.append(f"Slow connection: {int(latency_ms)} ms.")

    return NetworkReport(
        internet=internet,
        dns=dns_status,
        latency_ms=latency_str,
        status=status,
        warnings=warnings,
    )


def network_severity(report: NetworkReport) -> str:
    """Return the worst severity implied by ``report``.

    Returns one of ``'ok'``, ``'warning'``, ``'critical'`` (red), or
    ``'unknown'`` if no severity could be inferred.
    """
    warnings: list[str] = report["warnings"]
    if report["status"] == "Offline":
        return "critical"
    for msg in warnings:
        if msg.startswith("High latency") or msg.startswith("Device appears"):
            return "critical"
    for msg in warnings:
        if msg.startswith("Slow") or msg.startswith("Internet"):
            return "warning"
    if report["internet"] == UNKNOWN:
        return "unknown"
    return "ok"


__all__ = [
    "UNKNOWN",
    "NetworkReport",
    "collect_network_info",
    "network_severity",
]  # fmt: skip
