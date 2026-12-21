"""Shared safeguards for automated tests."""

import pytest

from agent.tests.network_guard import install_network_guard


@pytest.fixture(autouse=True)
def forbid_live_network(monkeypatch):
    install_network_guard(monkeypatch)
