"""Fail closed on remote network calls in automated tests."""

import ipaddress
import socket
from threading import local
from typing import Any

import pytest
from langchain_openai import ChatOpenAI


def check_address(address: Any, socket_pair: bool) -> None:
    """Allow only the local test servers."""
    if not isinstance(address, tuple) or len(address) < 2:
        raise RuntimeError("Network access is disabled during tests")
    host, port = address[:2]
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = host == "localhost"
    if not local or (not socket_pair and port not in (8000, 5173)):
        raise RuntimeError("Network access is disabled during tests")


def install_network_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Block real chat models and non-test network connections."""
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_sendto = socket.socket.sendto
    original_getaddrinfo = socket.getaddrinfo
    original_socketpair = socket.socketpair
    state = local()

    def connect(sock: socket.socket, address: Any) -> None:
        check_address(address, getattr(state, "socket_pair", False))
        original_connect(sock, address)

    def connect_ex(sock: socket.socket, address: Any) -> int:
        check_address(address, getattr(state, "socket_pair", False))
        return original_connect_ex(sock, address)

    def sendto(sock: socket.socket, data: bytes, *args: Any) -> int:
        check_address(args[-1], getattr(state, "socket_pair", False))
        return original_sendto(sock, data, *args)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if host not in (None, "localhost", "127.0.0.1", "::1"):
            raise RuntimeError("Network access is disabled during tests")
        return original_getaddrinfo(host, *args, **kwargs)

    def reject_model(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("Live model calls are disabled during tests")

    def socketpair(*args: Any, **kwargs: Any) -> Any:
        state.socket_pair = True
        try:
            return original_socketpair(*args, **kwargs)
        finally:
            state.socket_pair = False

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket.socket, "sendto", sendto)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket, "socketpair", socketpair)
    monkeypatch.setattr(ChatOpenAI, "_generate", reject_model)
    monkeypatch.setattr(ChatOpenAI, "_agenerate", reject_model)
