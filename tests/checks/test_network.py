"""Tests for ``checks/network.py`` — connectivity / DNS / latency probes."""

from __future__ import annotations

import socket
from unittest.mock import patch

import pytest

from ghostdoctor.checks.network import (
    UNKNOWN,
    _dns_probe,
    _http_probe,
    _tcp_probe,
    collect_network_info,
    network_severity,
)


# ---------------------------------------------------------------------------
# _http_probe
# ---------------------------------------------------------------------------


def test_http_probe_returns_status_and_latency() -> None:
    class _FakeResponse:
        status: int = 204

    fake_cm = _FakeResponse()

    class _FakeURLOpen:
        def __enter__(self) -> _FakeResponse:
            return fake_cm

        def __exit__(self, *args: object) -> None:
            return None

    with patch(
        "ghostdoctor.checks.network.urllib.request.urlopen", return_value=_FakeURLOpen()
    ):
        status, latency = _http_probe("https://example.test", timeout_s=2.0)

    assert status == 204
    assert isinstance(latency, float)
    assert latency >= 0.0


def test_http_probe_returns_none_on_urlerror() -> None:
    import urllib.error

    with patch(
        "ghostdoctor.checks.network.urllib.request.urlopen",
        side_effect=urllib.error.URLError("no route"),
    ):
        status, latency = _http_probe("https://example.test", timeout_s=2.0)
    assert status is None
    assert isinstance(latency, float)


def test_http_probe_returns_none_on_timeout() -> None:
    with patch(
        "ghostdoctor.checks.network.urllib.request.urlopen", side_effect=TimeoutError
    ):
        status, _ = _http_probe("https://example.test", timeout_s=2.0)
    assert status is None


# ---------------------------------------------------------------------------
# _tcp_probe
# ---------------------------------------------------------------------------


def test_tcp_probe_true_when_connection_succeeds() -> None:
    class _FakeSocket:
        def __enter__(self) -> "_FakeSocket":
            return self

        def __exit__(self, *args: object) -> None:
            return None

    with patch(
        "ghostdoctor.checks.network.socket.create_connection",
        return_value=_FakeSocket(),
    ):
        assert _tcp_probe(("example.com", 80), timeout_s=2.0) is True


def test_tcp_probe_false_on_oserror() -> None:
    with patch(
        "ghostdoctor.checks.network.socket.create_connection",
        side_effect=OSError("nope"),
    ):
        assert _tcp_probe(("example.com", 80), timeout_s=2.0) is False


def test_tcp_probe_false_on_timeout() -> None:
    with patch(
        "ghostdoctor.checks.network.socket.create_connection",
        side_effect=socket.timeout("slow"),
    ):
        assert _tcp_probe(("example.com", 80), timeout_s=2.0) is False


# ---------------------------------------------------------------------------
# _dns_probe
# ---------------------------------------------------------------------------


def test_dns_probe_returns_ip_on_success() -> None:
    with patch(
        "ghostdoctor.checks.network.socket.gethostbyname", return_value="1.2.3.4"
    ):
        ip, latency = _dns_probe("example.test", timeout_s=2.0)
    assert ip == "1.2.3.4"
    assert isinstance(latency, float)


def test_dns_probe_returns_none_on_failure() -> None:
    with patch(
        "ghostdoctor.checks.network.socket.gethostbyname",
        side_effect=socket.gaierror("nope"),
    ):
        ip, latency = _dns_probe("example.test", timeout_s=2.0)
    assert ip is None
    assert isinstance(latency, float)


# ---------------------------------------------------------------------------
# collect_network_info — end-to-end branching
# ---------------------------------------------------------------------------


def test_collect_network_info_online_with_low_latency() -> None:
    with patch("ghostdoctor.checks.network._check_internet", return_value=("OK", 42.0)):
        with patch("ghostdoctor.checks.network._check_dns", return_value="OK"):
            with patch(
                "ghostdoctor.checks.network._check_tcp_reachability", return_value=True
            ):
                report = collect_network_info()

    assert report["internet"] == "OK"
    assert report["dns"] == "OK"
    assert report["status"] == "Online"
    assert report["latency_ms"] == "42"
    assert network_severity(report) == "ok"


def test_collect_network_info_offline() -> None:
    with patch(
        "ghostdoctor.checks.network._check_internet", return_value=("Offline", None)
    ):
        with patch("ghostdoctor.checks.network._check_dns", return_value="Failed"):
            with patch(
                "ghostdoctor.checks.network._check_tcp_reachability", return_value=False
            ):
                report = collect_network_info()

    assert report["status"] == "Offline"
    assert any("offline" in msg.lower() for msg in report["warnings"])
    assert network_severity(report) == "critical"


def test_collect_network_info_tcp_fallback_upgrades_to_ok() -> None:
    # HTTPS probe failed → Offline. TCP connect succeeds → upgrade to OK.
    with patch(
        "ghostdoctor.checks.network._check_internet", return_value=("Offline", None)
    ):
        with patch("ghostdoctor.checks.network._check_dns", return_value="OK"):
            with patch(
                "ghostdoctor.checks.network._check_tcp_reachability", return_value=True
            ):
                report = collect_network_info()

    assert report["internet"] == "OK"
    assert report["latency_ms"] == UNKNOWN
    # Online + DNS OK → "Online"
    assert report["status"] == "Online"


def test_collect_network_info_degraded_when_dns_fails() -> None:
    with patch("ghostdoctor.checks.network._check_internet", return_value=("OK", 30.0)):
        with patch("ghostdoctor.checks.network._check_dns", return_value="Failed"):
            with patch(
                "ghostdoctor.checks.network._check_tcp_reachability", return_value=True
            ):
                report = collect_network_info()

    assert report["status"] == "Degraded"
    assert network_severity(report) == "warning"


@pytest.mark.parametrize(
    "latency, expected_prefix",
    [
        (250.0, ""),  # fast — no latency warning
        (750.0, "Slow"),
        (1500.0, "High latency"),
    ],
)
def test_collect_network_info_latency_thresholds(
    latency: float, expected_prefix: str
) -> None:
    with patch(
        "ghostdoctor.checks.network._check_internet", return_value=("OK", latency)
    ):
        with patch("ghostdoctor.checks.network._check_dns", return_value="OK"):
            with patch(
                "ghostdoctor.checks.network._check_tcp_reachability", return_value=True
            ):
                report = collect_network_info()

    matches = [msg for msg in report["warnings"] if msg.startswith(expected_prefix)]
    if expected_prefix:
        assert matches, (
            f"expected a {expected_prefix!r} warning, got {report['warnings']}"
        )
    else:
        # Fast latency: no warnings at all.
        assert report["warnings"] == []
