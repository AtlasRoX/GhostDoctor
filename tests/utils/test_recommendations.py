"""Tests for ``utils/recommendations.py`` -- pure recommendation helpers."""

from __future__ import annotations

import pytest

from ghostdoctor.checks.git import GitReport
from ghostdoctor.checks.network import NetworkReport
from ghostdoctor.checks.node import NodeReport
from ghostdoctor.checks.packages import PackageReport
from ghostdoctor.checks.python import PythonReport
from ghostdoctor.checks.storage import StorageReport
from ghostdoctor.utils.recommendations import (
    recommendations_for_git,
    recommendations_for_network,
    recommendations_for_node,
    recommendations_for_packages,
    recommendations_for_python,
    recommendations_for_storage,
    recommendations_for_system,
)


# ---------------------------------------------------------------------------
# System -- the input is a plain ``dict[str, str]``.
# ---------------------------------------------------------------------------


def test_recommendations_for_system_unknown_android_and_uptime() -> None:
    report: dict[str, str] = {
        "Android Version": "Unknown",
        "Uptime": "Unknown",
    }
    recs: list[str] = recommendations_for_system(report)
    assert "Run inside Termux to surface Android version metadata." in recs
    assert "Uptime unavailable; Linux-only probe (expected on non-Linux hosts)." in recs


def test_recommendations_for_system_termux_linux_produces_no_recs() -> None:
    report: dict[str, str] = {
        "Android Version": "13",
        "Uptime": "12345s",
    }
    assert recommendations_for_system(report) == []


def test_recommendations_for_system_only_uptime_unknown() -> None:
    report: dict[str, str] = {
        "Android Version": "13",
        "Uptime": "Unknown",
    }
    recs: list[str] = recommendations_for_system(report)
    assert recs == [
        "Uptime unavailable; Linux-only probe (expected on non-Linux hosts).",
    ]


# ---------------------------------------------------------------------------
# Storage.
# ---------------------------------------------------------------------------


@pytest.fixture
def storage_report() -> StorageReport:
    return StorageReport(
        total_space="100G",
        used="60G",
        free="40G",
        usage="60%",
        free_pct="40%",
        termux_storage_permission="Unknown",
        warnings=[],
    )


def test_recommendations_for_storage_healthy(
    storage_report: StorageReport,
) -> None:
    assert recommendations_for_storage(storage_report) == []


def test_recommendations_for_storage_low(storage_report: StorageReport) -> None:
    storage_report["free_pct"] = "8%"
    recs: list[str] = recommendations_for_storage(storage_report)
    assert recs == ["Free some storage -- disk is running low."]


def test_recommendations_for_storage_critical(storage_report: StorageReport) -> None:
    storage_report["free_pct"] = "3%"
    recs: list[str] = recommendations_for_storage(storage_report)
    assert recs == ["Free some storage -- disk is critically full."]


def test_recommendations_for_storage_unparseable_pct(
    storage_report: StorageReport,
) -> None:
    storage_report["free_pct"] = "weird"
    # Malformed values fall back to a healthy 100% so nothing fires.
    assert recommendations_for_storage(storage_report) == []


# ---------------------------------------------------------------------------
# Network.
# ---------------------------------------------------------------------------


@pytest.fixture
def network_report() -> NetworkReport:
    return NetworkReport(
        internet="OK",
        dns="OK",
        latency_ms="42",
        status="Online",
        warnings=[],
    )


def test_recommendations_for_network_online(network_report: NetworkReport) -> None:
    assert recommendations_for_network(network_report) == []


def test_recommendations_for_network_offline(network_report: NetworkReport) -> None:
    network_report["status"] = "Offline"
    recs: list[str] = recommendations_for_network(network_report)
    assert recs == ["Reconnect to the internet."]


def test_recommendations_for_network_degraded(network_report: NetworkReport) -> None:
    network_report["status"] = "Degraded"
    recs: list[str] = recommendations_for_network(network_report)
    assert recs == [
        "DNS resolution is failing; check your network configuration.",
    ]


# ---------------------------------------------------------------------------
# Packages.
# ---------------------------------------------------------------------------


@pytest.fixture
def package_report() -> PackageReport:
    return PackageReport(
        pkg_status="Available",
        pkg_path="/data/data/com.termux/files/usr/bin/pkg",
        apt_status="Available",
        apt_path="/data/data/com.termux/files/usr/bin/apt",
        installed_count="500",
        upgradeable_count="10",
        warnings=[],
    )


def test_recommendations_for_packages_all_available(
    package_report: PackageReport,
) -> None:
    assert recommendations_for_packages(package_report) == []


def test_recommendations_for_packages_missing_pkg(
    package_report: PackageReport,
) -> None:
    package_report["pkg_status"] = "Missing"
    recs: list[str] = recommendations_for_packages(package_report)
    assert recs == ["Install pkg to enable Termux package management."]


def test_recommendations_for_packages_missing_both(
    package_report: PackageReport,
) -> None:
    package_report["pkg_status"] = "Missing"
    package_report["apt_status"] = "Missing"
    recs: list[str] = recommendations_for_packages(package_report)
    assert "Install pkg to enable Termux package management." in recs
    assert "Install apt to enable Debian package management." in recs
    assert len(recs) == 2


# ---------------------------------------------------------------------------
# Python.
# ---------------------------------------------------------------------------


@pytest.fixture
def python_report() -> PythonReport:
    return PythonReport(
        python_status="Available",
        version="3.13.3",
        executable="/usr/bin/python",
        pip_status="Available",
        pip_version="26.1.1",
        venv_status="Available",
        virtual_env="None",
        site_packages="/usr/lib/python3.13/site-packages",
        architecture="64-bit",
        warnings=[],
    )


def test_recommendations_for_python_all_available(
    python_report: PythonReport,
) -> None:
    assert recommendations_for_python(python_report) == []


def test_recommendations_for_python_missing_pip(python_report: PythonReport) -> None:
    python_report["pip_status"] = "Missing"
    recs: list[str] = recommendations_for_python(python_report)
    assert recs == ["Install pip to manage Python packages."]


def test_recommendations_for_python_missing_venv(python_report: PythonReport) -> None:
    python_report["venv_status"] = "Missing"
    recs: list[str] = recommendations_for_python(python_report)
    assert recs == [
        "Install the venv module to create isolated Python environments.",
    ]


def test_recommendations_for_python_old_warning(python_report: PythonReport) -> None:
    python_report["warnings"] = ["Python 3.9.0 is older than the supported 3.10."]
    recs: list[str] = recommendations_for_python(python_report)
    assert recs == ["Upgrade Python to 3.10 or newer."]


# ---------------------------------------------------------------------------
# Node.js.
# ---------------------------------------------------------------------------


@pytest.fixture
def node_report() -> NodeReport:
    return NodeReport(
        node_status="Available",
        node_path="/usr/bin/node",
        node_version="22.16.0",
        npm_status="Available",
        npm_path="/usr/bin/npm",
        npm_version="10.5.0",
        npx_status="Available",
        npx_path="/usr/bin/npx",
        npx_version="10.5.0",
        pnpm_status="Missing",
        pnpm_path="Unknown",
        pnpm_version="Unknown",
        yarn_status="Missing",
        yarn_path="Unknown",
        yarn_version="Unknown",
        bun_status="Missing",
        bun_path="Unknown",
        bun_version="Unknown",
        warnings=[],
    )


def test_recommendations_for_node_missing_node(node_report: NodeReport) -> None:
    node_report["node_status"] = "Missing"
    recs: list[str] = recommendations_for_node(node_report)
    # When node is missing, only the node rec fires -- the
    # "optional tool missing" recs require node to be installed.
    assert recs == ["Install Node.js to enable JavaScript tooling."]


def test_recommendations_for_node_node_present_all_optionals(
    node_report: NodeReport,
) -> None:
    recs: list[str] = recommendations_for_node(node_report)
    assert "Install yarn if you prefer it as a package manager." in recs
    assert "Install pnpm for fast, disk-efficient package installs." in recs
    assert "Install npm alongside Node.js." not in recs


def test_recommendations_for_node_missing_npm(node_report: NodeReport) -> None:
    node_report["npm_status"] = "Missing"
    recs: list[str] = recommendations_for_node(node_report)
    assert "Install npm alongside Node.js." in recs


# ---------------------------------------------------------------------------
# Git.
# ---------------------------------------------------------------------------


@pytest.fixture
def git_report() -> GitReport:
    return GitReport(
        git_status="Available",
        version="2.49.0",
        executable="/usr/bin/git",
        user_name="Alice",
        user_email="alice@example.com",
        ssh_key="id_ed25519.pub",
        global_config="Exists",
        warnings=[],
    )


def test_recommendations_for_git_fully_configured(git_report: GitReport) -> None:
    assert recommendations_for_git(git_report) == []


def test_recommendations_for_git_missing_binary(git_report: GitReport) -> None:
    git_report["git_status"] = "Missing"
    recs: list[str] = recommendations_for_git(git_report)
    assert "Install Git to enable version control." in recs


def test_recommendations_for_git_missing_user(git_report: GitReport) -> None:
    git_report["user_name"] = "Not Set"
    git_report["user_email"] = "Not Set"
    recs: list[str] = recommendations_for_git(git_report)
    assert "Configure Git user name (git config --global user.name ...)." in recs
    assert "Configure Git email (git config --global user.email ...)." in recs


def test_recommendations_for_git_unknown_user(git_report: GitReport) -> None:
    git_report["user_name"] = "Unknown"
    git_report["user_email"] = "Unknown"
    recs: list[str] = recommendations_for_git(git_report)
    assert "Configure Git user name (git config --global user.name ...)." in recs
    assert "Configure Git email (git config --global user.email ...)." in recs


def test_recommendations_for_git_missing_ssh_key(git_report: GitReport) -> None:
    git_report["ssh_key"] = "Not Found"
    recs: list[str] = recommendations_for_git(git_report)
    assert "Generate an SSH key (ssh-keygen -t ed25519) for Git remotes." in recs
