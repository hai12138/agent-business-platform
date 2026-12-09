"""Fixed trusted HTTPS origin with one caller-owned absolute network deadline."""

import http.client
import ipaddress
import os
import re
import socket
import ssl
from typing import cast

from agent_platform_api.provider_execution.deadline import NetworkDeadline


def account_tls_context() -> ssl.SSLContext:
    """Prepare local CA material before starting any account-read batch."""
    if "SSLKEYLOGFILE" in os.environ:
        raise ValueError("account_reader_tls")
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


class AccountHTTPSConnection(http.client.HTTPSConnection):
    def __init__(
        self,
        host: str,
        port: int,
        deadline: NetworkDeadline,
        *,
        context: ssl.SSLContext,
        plain_http: bool = False,
    ) -> None:
        deadline.remaining()
        if (
            not re.fullmatch(r"[A-Za-z0-9.:-]+", host)
            or type(port) is not int
            or not 1 <= port <= 65535
            or "SSLKEYLOGFILE" in os.environ
        ):
            raise ValueError("account_reader_origin")
        if (
            not isinstance(context, ssl.SSLContext)
            or not context.check_hostname
            or context.verify_mode != ssl.CERT_REQUIRED
            or context.minimum_version < ssl.TLSVersion.TLSv1_2
        ):
            raise ValueError("account_reader_tls")
        super().__init__(host, port, timeout=deadline.remaining(), context=context)
        self._trusted_context, self._deadline = context, deadline
        self._plain_http = plain_http

        class Response(http.client.HTTPResponse):
            def _read_status(self) -> tuple[str, int, str]:
                deadline.remaining()
                result = super()._read_status()  # type: ignore[misc]
                deadline.remaining()
                return cast(tuple[str, int, str], result)

            def begin(self) -> None:
                deadline.remaining()
                super().begin()
                deadline.remaining()

        self.response_class = Response

    def connect(self) -> None:
        self._deadline.remaining()
        if getattr(self, "_tunnel_host", None) is not None:
            raise ValueError("account_reader_origin")
        answers = self._deadline.resolve(
            lambda: socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)
        )
        # Prefer IPv4 when both exist; select only once, with no connect fallback/retry.
        family, kind, protocol, _, address = min(
            (row for row in answers if row[0] in (socket.AF_INET, socket.AF_INET6)),
            key=lambda row: row[0] != socket.AF_INET,
        )
        expected = ipaddress.ip_address(address[0])
        raw = socket.socket(family, kind, protocol)
        try:
            self._deadline.track(raw)
            raw.connect(address)
            self._deadline.remaining()
            if ipaddress.ip_address(raw.getpeername()[0]) != expected:
                raise ValueError("account_reader_origin")
            if self._plain_http:  # internal Keycloak URL only (container network)
                self.sock = raw
                return
            self.sock = self._trusted_context.wrap_socket(
                raw, server_hostname=self.host, do_handshake_on_connect=False
            )
            self._deadline.track(self.sock)
            self.sock.do_handshake()
            self._deadline.remaining()
        except BaseException:
            self.close()
            raw.close()
            raise
