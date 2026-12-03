"""REST row reads for dataset sync: GET only, paged, rate limited, size and page capped.

Connection rules follow `rest.py`: destination pinned to an approved address, no redirects, bearer
credential through the credential port, TLS except loopback http in TEST, JSON only, 1 MiB per
response. Values never reach logs or error codes."""

from __future__ import annotations

import http.client
import json
import socket
import ssl
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any
from urllib.parse import urlencode, urlsplit

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .configuration import RestBinding
from .credentials import CredentialPort, CredentialUnavailable

MAX_PAGES = 10_000
MAX_RESPONSE_BYTES = 1_048_576
MAX_RETRY_AFTER = 60.0
MAX_RETRIES = 3
RETRY_STATUSES = (429, 503)


class TokenBucket:
    """`rate` requests per second; one request needs one token. Injectable clock for tests."""

    def __init__(
        self,
        rate: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.rate, self._clock, self._sleep = rate, clock, sleep
        self._tokens, self._at = 1.0, clock()

    def take(self) -> None:
        now = self._clock()
        self._tokens = min(1.0, self._tokens + (now - self._at) * self.rate)
        self._at = now
        if self._tokens < 1.0:
            wait = (1.0 - self._tokens) / self.rate
            self._sleep(wait)
            self._at = self._clock()
            self._tokens = 1.0
        self._tokens -= 1.0


def dig(item: Any, path: str) -> Any:
    for part in path.split("."):
        if not isinstance(item, dict) or part not in item:
            return None
        item = item[part]
    return item


def list_items(body: Any, list_path: str) -> list[Any]:
    found = dig(body, list_path) if list_path else body
    if not isinstance(found, list):
        raise CapabilityConflict("source_response_invalid")
    return found


class RestRowReader:
    def __init__(
        self,
        binding: RestBinding,
        credentials: CredentialPort | None,
        *,
        rate: float = 2.0,
        bucket: TokenBucket | None = None,
        sleep: Callable[[float], None] = time.sleep,
        transport: Callable[[str, dict[str, str]], tuple[int, dict[str, str], bytes]] | None = None,
    ) -> None:
        self.binding = RestBinding.model_validate(binding.model_dump(mode="json"))
        self.credentials, self._sleep = credentials, sleep
        self.bucket = bucket or TokenBucket(rate, sleep=sleep)
        self._transport = transport or self._http

    # -- one request ------------------------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        binding = self.binding
        if binding.credential_ref is not None:
            try:
                if self.credentials is None:
                    raise CredentialUnavailable()
                secret = self.credentials.resolve(binding.credential_ref, binding.environment)
                if not secret.bearer_token or any(c in secret.bearer_token for c in "\r\n\x00"):
                    raise CredentialUnavailable()
                headers["Authorization"] = "Bearer " + secret.bearer_token
            except CredentialUnavailable:
                raise CapabilityConflict("credential_unavailable") from None
        return headers

    def _http(self, target: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        require_standalone_dispatch()
        binding = self.binding
        if binding.environment != "TEST" or not binding.enabled:
            raise CapabilityConflict("binding_mismatch")
        parsed = urlsplit(binding.origin)
        host = parsed.hostname
        assert host is not None
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        connection = http.client.HTTPConnection(host, port, timeout=30)
        try:
            addresses = {
                str(record[4][0])
                for record in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            }
            allowed = addresses.intersection(binding.approved_addresses)
            if not allowed:
                raise CapabilityConflict("destination_not_approved")
            connection.sock = socket.create_connection((sorted(allowed)[0], port), 30)
            if parsed.scheme == "https":
                connection.sock = ssl.create_default_context().wrap_socket(
                    connection.sock, server_hostname=host
                )
            connection.request("GET", target, headers=headers)
            response = connection.getresponse()
            body = response.read(MAX_RESPONSE_BYTES + 1)
            return (
                response.status,
                {k.lower(): v for k, v in response.getheaders()},
                body,
            )
        except (OSError, http.client.HTTPException):
            raise CapabilityConflict("source_unavailable") from None
        finally:
            connection.close()

    def fetch(self, path: str, params: Sequence[tuple[str, str]]) -> Any:
        """One GET with rate limiting and bounded Retry-After handling."""
        query = urlencode(params)
        target = self.binding.path if not path else path
        target = target + ("?" + query if query else "")
        headers = self._headers()
        for attempt in range(MAX_RETRIES + 1):
            self.bucket.take()
            status, response_headers, body = self._transport(target, headers)
            if status in RETRY_STATUSES:
                if attempt == MAX_RETRIES:
                    raise CapabilityConflict("source_rate_limited")
                try:
                    wait = float(response_headers.get("retry-after", "1"))
                except ValueError:
                    wait = 1.0
                self._sleep(min(max(wait, 0.0), MAX_RETRY_AFTER))
                continue
            if status != 200:
                raise CapabilityConflict("source_http_rejected")
            if len(body) > MAX_RESPONSE_BYTES:
                raise CapabilityConflict("source_response_too_large")
            try:
                return json.loads(body)
            except ValueError:
                raise CapabilityConflict("source_response_invalid") from None
        raise CapabilityConflict("source_rate_limited")

    # -- pages ------------------------------------------------------------------------------
    def read_pages(
        self,
        path: str,
        params: Mapping[str, str | None],
        list_path: str,
        fields: Sequence[str],
        *,
        page_param: str | None,
        page_size_param: str | None,
        page_size: int = 100,
        page_start: int = 1,
        filters: Mapping[str, str] | None = None,
        time_window: tuple[tuple[str, str] | None, tuple[str, str] | None] = (None, None),
        max_pages: int = MAX_PAGES,
    ) -> Iterator[list[tuple[Any, ...]]]:
        """Pages of rows (one tuple per item, in `fields` order) until a short or empty page."""
        base: list[tuple[str, str]] = [(k, v) for k, v in (filters or {}).items()]
        base += [pair for pair in time_window if pair is not None]
        number = page_start
        for _ in range(max_pages):
            query = list(base)
            if page_size_param:
                query.append((page_size_param, str(page_size)))
            if page_param:
                query.append((page_param, str(number)))
            items = list_items(self.fetch(path, query), list_path)
            if not items:
                return
            yield [tuple(dig(item, f) for f in fields) for item in items]
            if not page_param or len(items) < page_size:
                return
            number += 1
        raise CapabilityConflict("page_limit")
