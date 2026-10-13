"""Block sockets in analyst validator children. Imported automatically from PYTHONPATH."""

import socket


def _blocked(*_args, **_kwargs):
    raise OSError("OFFLINE_NETWORK_BLOCKED")


class _Guard(socket.socket):
    def connect(self, *_args, **_kwargs):
        _blocked()

    def connect_ex(self, *_args, **_kwargs):
        _blocked()


socket.socket = _Guard
socket.create_connection = _blocked
socket.create_server = _blocked
