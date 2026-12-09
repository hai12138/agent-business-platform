"""Small JSON exchanges at one trusted origin; no proxy, redirect or retry machinery."""

import http.client
import json
import math
import re
from contextlib import suppress
from typing import Any, cast
from urllib.parse import unquote

from agent_platform_api.provider_execution.deadline import NetworkDeadline

from .connection import AccountHTTPSConnection, account_tls_context


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _number(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError
    return number


def _body(response: http.client.HTTPResponse, deadline: NetworkDeadline) -> bytes:
    data = bytearray()
    metadata = 0
    if response.chunked:
        # Deliberately small HTTP subset: no extensions or trailers. Parse framing
        # directly because stdlib read1 accepts truncated trailers and unchecked CRLF.
        stream = response.fp
        if stream is None:
            raise ValueError
        while True:
            deadline.remaining()
            line = stream.readline(34)
            metadata += len(line) + 2
            if metadata > 65536:
                raise ValueError
            if re.fullmatch(rb"[0-9a-fA-F]{1,32}\r\n", line) is None:
                raise ValueError
            size = int(line, 16)
            if len(data) + size > 65536:
                raise ValueError
            block = stream.read(size + 2)
            deadline.remaining()
            if len(block) != size + 2 or block[-2:] != b"\r\n":
                raise ValueError
            if size == 0:
                return bytes(data)
            data.extend(block[:-2])
    expected = response.headers.get("Content-Length")
    if expected is not None and (
        not expected.isascii() or not expected.isdigit() or int(expected) > 65536
    ):
        raise ValueError
    while True:
        deadline.remaining()
        block = response.read1(65537 - len(data))
        deadline.remaining()
        data.extend(block)
        if len(data) > 65536:
            raise ValueError
        if not block:
            if expected is not None and len(data) != int(expected):
                raise ValueError
            return bytes(data)


class AccountLabelTransport:
    def __init__(self, host: str, port: int, *, plain_http: bool = False) -> None:
        self._host, self._port, self._plain_http = host, port, plain_http
        self._context = account_tls_context()

    def exchange(
        self,
        method: str,
        path: str,
        body: bytes | None,
        headers: dict[str, str],
        deadline: NetworkDeadline,
    ) -> dict[str, object]:
        connection = None
        response = None
        try:
            deadline.remaining()
            normalized = {key.lower(): value for key, value in headers.items()}
            if (
                method not in {"GET", "POST"}
                or not path.startswith("/")
                or path.startswith("//")
                or re.fullmatch(r"/[A-Za-z0-9/._~%:@!$&'()*+,;=-]*", path) is None
                or any(part in {".", ".."} for part in unquote(path).split("/"))
                or re.search(r"%(?![0-9a-fA-F]{2})", path)
                or len(normalized) != len(headers)
                or set(normalized) - {"authorization", "content-type"}
                or any(
                    re.fullmatch(r"[\x20-\x7e]{1,16384}", value) is None
                    for value in normalized.values()
                )
                or (method == "GET" and body is not None)
                or (body is not None and (not isinstance(body, bytes) or len(body) > 65536))
            ):
                raise ValueError
            connection = AccountHTTPSConnection(
                self._host,
                self._port,
                deadline,
                context=self._context,
                plain_http=self._plain_http,
            )
            connection.request(
                method,
                path,
                body=body,
                headers=normalized
                | {
                    "accept": "application/json",
                    "accept-encoding": "identity",
                },
            )
            deadline.remaining()
            response = connection.getresponse()
            deadline.remaining()
            names = ("Content-Type", "Content-Length", "Content-Encoding", "Transfer-Encoding")
            if (
                response.status != 200
                or any(len(response.headers.get_all(name, [])) > 1 for name in names)
                or response.headers.get_content_type() != "application/json"
                or response.headers.get("Content-Encoding") not in (None, "identity")
                or response.headers.get("Transfer-Encoding") not in (None, "chunked")
                or (response.chunked and "Content-Length" in response.headers)
            ):
                raise ValueError
            value: Any = json.loads(
                _body(response, deadline).decode("utf-8"),
                object_pairs_hook=_unique,
                parse_constant=_number,
                parse_float=_number,
            )
            deadline.remaining()
            if not isinstance(value, dict):
                raise ValueError
            return cast(dict[str, object], value)
        except (
            OSError,
            ValueError,
            TypeError,
            StopIteration,
            RecursionError,
            http.client.HTTPException,
        ):
            raise ValueError("account_reader_response") from None
        finally:
            with suppress(OSError):
                if response is not None:
                    response.close()
            with suppress(OSError):
                if connection is not None:
                    connection.close()
