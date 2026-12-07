"""Isolated fixtures; the suite never contacts external services."""
import socket

import pytest


@pytest.fixture(autouse=True)
def deny_external_network(monkeypatch):
    original = socket.socket.connect

    def guarded(sock, address):
        if isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"}:
            return original(sock, address)
        raise AssertionError(f"External network is forbidden in tests: {address}")

    monkeypatch.setattr(socket.socket, "connect", guarded)
