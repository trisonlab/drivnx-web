import socket
import threading

import pytest


@pytest.fixture
def escaped_errors(monkeypatch: pytest.MonkeyPatch) -> list[BaseException | None]:
    """Errors that left a job's thread. Python prints these, and pytest would otherwise take them."""
    escaped: list[BaseException | None] = []
    monkeypatch.setattr(
        threading, "excepthook", lambda args: escaped.append(args.exc_value)
    )
    return escaped


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any socket connection fails the test: AI tests run on the fake provider and recordings (DRIVN-74/AC-32)."""

    def refuse(_socket: socket.socket, address: object) -> None:
        raise AssertionError(f"a test tried to connect to {address}")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
