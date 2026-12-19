"""REST row reads for dataset sync: GET or POST (JSON body), paged, rate limited, size capped.

Connection rules follow `rest.py`: destination pinned to an approved address, no redirects,
credential (bearer / API key / basic) through the credential port, TLS except loopback http in TEST,
JSON only, 1 MiB per response. Values never reach logs or error codes.

Paging stops only on an empty page, a missing next cursor or the declared total; a short page is
not the end. A declared total that exceeds the rows read fails with `source_incomplete`.
Error codes: http_401/403/404/4xx/5xx, rate_limited, timeout, tls_failed, network_unreachable,
invalid_response, response_too_large, destination_not_approved, credential_unavailable."""

from __future__ import annotations

import http.client
import json
import socket
import ssl
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode, urlsplit

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .configuration import RestBinding
from .credentials import CredentialPort, CredentialUnavailable
from .rest_auth import auth_parts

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
        raise CapabilityConflict("invalid_response")
    return found


def set_path(target: dict[str, Any], dotted: str, value: Any) -> None:
    """`a.b` sets target["a"]["b"]; used for body parameters of a POST."""
    parts = dotted.split(".")
    for part in parts[:-1]:
        child = target.setdefault(part, {})
        if not isinstance(child, dict):
            raise CapabilityConflict("invalid_response")
        target = child
    target[parts[-1]] = value


@dataclass(frozen=True)
class RestPlan:
    """How one endpoint is read: method, paging mode and parameter names, and where they go."""

    method: str = "GET"
    pagination: str = "page_number"  # none | page_number | offset | cursor
    page_param: str | None = None
    page_size_param: str | None = None
    offset_param: str | None = None
    limit_param: str | None = None
    cursor_param: str | None = None
    cursor_path: str | None = None
    total_path: str | None = None
    body_params: frozenset[str] = frozenset()
    body_template: Mapping[str, Any] = field(default_factory=dict)


def _status_code(status: int) -> str:
    if status in (401, 403, 404):
        return f"http_{status}"
    return (
        "http_4xx" if 400 <= status < 500 else "http_5xx" if status >= 500 else "invalid_response"
    )


class RestRowReader:
    def __init__(
        self,
        binding: RestBinding,
        credentials: CredentialPort | None,
        *,
        rate: float = 2.0,
        bucket: TokenBucket | None = None,
        sleep: Callable[[float], None] = time.sleep,
        transport: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
    ) -> None:
        self.binding = RestBinding.model_validate(binding.model_dump(mode="json"))
        self.credentials, self._sleep = credentials, sleep
        self.bucket = bucket or TokenBucket(rate, sleep=sleep)
        self._transport = transport or self._http

    # -- one request ------------------------------------------------------------------------
    def _auth(self) -> tuple[dict[str, str], list[tuple[str, str]]]:
        try:
            return auth_parts(self.binding, self.credentials)
        except CredentialUnavailable:
            raise CapabilityConflict("credential_unavailable") from None

    def _http(
        self, target: str, headers: dict[str, str], method: str = "GET", body: bytes | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        require_standalone_dispatch()
        binding = self.binding
        if binding.environment != "TEST" or not binding.enabled:
            raise CapabilityConflict("binding_mismatch")
        parsed = urlsplit(binding.origin)
        host = parsed.hostname
        assert host is not None
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        timeout = binding.timeout_seconds
        connection = http.client.HTTPConnection(host, port, timeout=timeout)
        try:
            addresses = {
                str(record[4][0])
                for record in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            }
            allowed = addresses.intersection(binding.approved_addresses)
            if not allowed:
                raise CapabilityConflict("destination_not_approved")
            connection.sock = socket.create_connection((sorted(allowed)[0], port), timeout)
            if parsed.scheme == "https":
                connection.sock = ssl.create_default_context().wrap_socket(
                    connection.sock, server_hostname=host
                )
            connection.request(method, target, body=body, headers=headers)
            response = connection.getresponse()
            payload = response.read(MAX_RESPONSE_BYTES + 1)
            return (
                response.status,
                {k.lower(): v for k, v in response.getheaders()},
                payload,
            )
        except ssl.SSLError:
            raise CapabilityConflict("tls_failed") from None
        except TimeoutError:
            raise CapabilityConflict("timeout") from None
        except (OSError, http.client.HTTPException):
            raise CapabilityConflict("network_unreachable") from None
        finally:
            connection.close()

    def fetch(
        self,
        path: str,
        params: Sequence[tuple[str, str]],
        *,
        method: str = "GET",
        body: Mapping[str, Any] | None = None,
    ) -> Any:
        """One request with rate limiting and bounded Retry-After handling."""
        auth_headers, auth_query = self._auth()
        headers = {"Accept": "application/json", **auth_headers}
        payload: bytes | None = None
        if method != "GET":
            headers["Content-Type"] = "application/json"
            payload = json.dumps(body or {}, ensure_ascii=False, allow_nan=False).encode()
        query = urlencode([*auth_query, *params])
        target = self.binding.path if not path else path
        target = target + ("?" + query if query else "")
        for attempt in range(MAX_RETRIES + 1):
            self.bucket.take()
            if method == "GET":
                status, response_headers, raw = self._transport(target, headers)
            else:
                status, response_headers, raw = self._transport(target, headers, method, payload)
            if status in RETRY_STATUSES:
                if attempt == MAX_RETRIES:
                    raise CapabilityConflict("rate_limited")
                try:
                    wait = float(response_headers.get("retry-after", "1"))
                except ValueError:
                    wait = 1.0
                self._sleep(min(max(wait, 0.0), MAX_RETRY_AFTER))
                continue
            if status != 200:
                raise CapabilityConflict(_status_code(status))
            if len(raw) > MAX_RESPONSE_BYTES:
                raise CapabilityConflict("response_too_large")
            try:
                return json.loads(raw)
            except ValueError:
                raise CapabilityConflict("invalid_response") from None
        raise CapabilityConflict("rate_limited")

    # -- pages ------------------------------------------------------------------------------
    def read_pages(
        self,
        path: str,
        params: Mapping[str, str | None],
        list_path: str,
        fields: Sequence[str],
        *,
        page_param: str | None = None,
        page_size_param: str | None = None,
        page_size: int = 100,
        page_start: int = 1,
        filters: Mapping[str, str] | None = None,
        time_window: tuple[tuple[str, str] | None, tuple[str, str] | None] = (None, None),
        max_pages: int = MAX_PAGES,
        plan: RestPlan | None = None,
    ) -> Iterator[list[tuple[Any, ...]]]:
        """Pages of rows (one tuple per item, in `fields` order) until the source is done."""
        plan = plan or RestPlan(
            pagination="page_number" if page_param else "none",
            page_param=page_param,
            page_size_param=page_size_param,
        )
        base: list[tuple[str, str]] = [(k, v) for k, v in (filters or {}).items()]
        base += [pair for pair in time_window if pair is not None]
        number, offset, cursor = page_start, 0, None
        total: int | None = None
        rows, previous = 0, None
        for _ in range(max_pages):
            pairs = list(base)
            size_name = (
                plan.limit_param
                if plan.pagination in ("offset", "cursor")
                else plan.page_size_param
            )
            if size_name:
                pairs.append((size_name, str(page_size)))
            if plan.pagination == "page_number" and plan.page_param:
                pairs.append((plan.page_param, str(number)))
            elif plan.pagination == "offset" and plan.offset_param:
                pairs.append((plan.offset_param, str(offset)))
            elif plan.pagination == "cursor" and plan.cursor_param and cursor is not None:
                pairs.append((plan.cursor_param, str(cursor)))
            query = [(k, v) for k, v in pairs if k not in plan.body_params]
            body: dict[str, Any] | None = None
            if plan.method != "GET":
                body = json.loads(json.dumps(plan.body_template))
                for name, value in pairs:
                    if name in plan.body_params:
                        set_path(
                            body,
                            name,
                            int(value)
                            if value.lstrip("-").isdigit()
                            and name
                            in (
                                plan.page_param,
                                plan.page_size_param,
                                plan.offset_param,
                                plan.limit_param,
                            )
                            else value,
                        )
            response = self.fetch(path, query, method=plan.method, body=body)
            items = list_items(response, list_path)
            if plan.total_path and total is None:
                declared = dig(response, plan.total_path)
                if isinstance(declared, int | float) and not isinstance(declared, bool):
                    total = int(declared)
            if not items:
                break
            signature = json.dumps(items[:3], sort_keys=True, default=str)
            if plan.pagination != "none" and signature == previous:
                raise CapabilityConflict("pagination_stuck")
            previous = signature
            yield [tuple(dig(item, f) for f in fields) for item in items]
            rows += len(items)
            if plan.pagination == "none" or (total is not None and rows >= total):
                break
            if plan.pagination == "cursor":
                following = dig(response, plan.cursor_path or "")
                if following in (None, ""):
                    break
                if following == cursor:
                    raise CapabilityConflict("pagination_stuck")
                cursor = following
            elif plan.pagination == "offset":
                offset += len(items)
            else:
                number += 1
        else:
            raise CapabilityConflict("page_limit")
        if total is not None and rows < total:
            raise CapabilityConflict("source_incomplete")
