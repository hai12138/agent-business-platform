"""Explicit TEST-only localhost TLS origin for the retained rc2 public HTTP service.

Inert until separately served. No qualification, discovery, credential resolution or retries.
The fixed plaintext hop is localhost:19380; its deployment still needs actual network evidence.
"""

import asyncio
import http.client
import ipaddress
import re
import socket
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from starlette.types import Receive, Scope, Send

from agent_platform_api.provider_execution.deadline import NetworkDeadline

from .normal_rc2_transport import normal_read_allowed, normal_request_allowed
from .origins import engine_upstream, host_allowed, upstream_address_allowed
from .rc2_codec import Rc2WireRequest
from .rc2_provisioning import ProvisioningPlan

_ID = r"[A-Za-z0-9_-]{1,128}"
_JSON = re.compile(rf"/api/v1/(?:datasets|retrieval|datasets/{_ID}/chunks)")
_UPLOAD = re.compile(rf"/api/v1/datasets/{_ID}/documents")
_READ = re.compile(rf"/api/v1/datasets/{_ID}/documents/{_ID}/chunks\?page=1&page_size=20")
_MULTIPART = re.compile(r"multipart/form-data; boundary=rc2-[0-9a-f]{64}")


class EdgeError(Exception):
    pass


@dataclass(frozen=True)
class _Request:
    method: str
    path: str
    content_type: str
    body: bytes = field(repr=False)
    authorization: str = field(repr=False)


class _FixedConnection(http.client.HTTPConnection):
    def __init__(self, address: str, deadline: NetworkDeadline) -> None:
        if not upstream_address_allowed(address):
            raise EdgeError("rc2_edge_unverified")
        host, port = engine_upstream()
        super().__init__(host, port, timeout=deadline.remaining())
        self.address, self.deadline, self.upstream_port = address, deadline, port

    def connect(self) -> None:
        if getattr(self, "_tunnel_host", None) is not None:
            raise EdgeError("rc2_edge_denied")
        raw = socket.create_connection(
            (self.address, self.upstream_port), self.deadline.remaining()
        )
        try:
            self.deadline.track(raw)
            if str(ipaddress.ip_address(raw.getpeername()[0])) != self.address:
                raise EdgeError("rc2_edge_unverified")
            self.sock = raw
        except BaseException:
            raw.close()
            raise


def _forward(request: _Request, expires: float) -> bytes:
    """One fixed peer, one request, bounded lifetime including executor queue delay."""
    deadline = NetworkDeadline(min(20.0, expires - time.monotonic()))
    connection = None
    try:
        upstream_host, upstream_port = engine_upstream()
        rows = deadline.resolve(
            lambda: socket.getaddrinfo(upstream_host, upstream_port, type=socket.SOCK_STREAM)
        )
        addresses = {str(ipaddress.ip_address(row[4][0])) for row in rows}
        if not addresses or any(not upstream_address_allowed(a) for a in addresses):
            raise EdgeError("rc2_edge_unverified")
        connection = _FixedConnection(sorted(addresses)[0], deadline)
        connection.connect()
        deadline.remaining()
        connection.request(
            request.method,
            request.path,
            request.body or None,
            {
                "Authorization": request.authorization,
                "Accept": "application/json",
                "Content-Type": request.content_type,
            },
        )
        response = connection.getresponse()
        if (
            response.status != 200
            or response.getheader("Content-Encoding", "identity") != "identity"
            or response.getheader("Content-Type", "").split(";", 1)[0].strip() != "application/json"
        ):
            raise EdgeError("rc2_edge_unverified")
        body = response.read(1048577)
        deadline.remaining()
        if len(body) > 1048576:
            raise EdgeError("rc2_edge_unverified")
        return body
    except Exception:
        raise EdgeError("rc2_edge_unverified") from None
    finally:
        if connection is not None:
            connection.close()
        deadline.close()


class Rc2LocalEdge:
    """Finite infrastructure edge, never a source of execution or provisioning authority."""

    def __init__(
        self,
        origin: str,
        *,
        allow_data: bool,
        provisioning: ProvisioningPlan | None = None,
        allow_normal_readback: bool = False,
    ) -> None:
        parsed = urlsplit(origin)
        try:
            valid = (
                parsed.scheme == "https"
                and host_allowed(parsed.hostname)
                and parsed.port is not None
                and 1024 <= parsed.port <= 65535
                and origin == f"https://{parsed.hostname}:{parsed.port}"
                and type(allow_data) is bool
                and type(allow_normal_readback) is bool
                and (allow_data or provisioning is not None)
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("rc2_edge_configuration")
        if provisioning is not None:
            provisioning.validate()
        self.origin, self.host = origin, origin.removeprefix("https://")
        self.allow_data, self.provisioning = allow_data, provisioning
        self.allow_normal_readback = allow_normal_readback
        self._slot = asyncio.Semaphore(1)

    def _limit(self, method: str, path: str, content_type: str) -> int:
        if self.allow_data:
            if (
                self.allow_normal_readback
                and method == "GET"
                and content_type == "application/json"
                and normal_read_allowed(path)
            ):
                return 0
            if method == "GET" and _READ.fullmatch(path) and content_type == "application/json":
                return 0
            if method == "POST" and _JSON.fullmatch(path) and content_type == "application/json":
                return 65536
            if method == "POST" and _UPLOAD.fullmatch(path) and _MULTIPART.fullmatch(content_type):
                return 2 * 1024 * 1024 + 65536
            # Removing one document (CR-KNOWLEDGE-DOCUMENT-DELETE); the body shape is checked
            # against the transport's own rule once it has been read.
            json_body = content_type == "application/json"
            if method == "DELETE" and _UPLOAD.fullmatch(path) and json_body:
                return 512
        if self.provisioning is not None and content_type == "application/json":
            plan = self.provisioning
            base = f"/api/v1/providers/{plan.provider_id}/instances"
            detail = base + "/" + plan.instance_name
            if method == "GET" and path in (
                base,
                detail,
                detail + "/models",
                "/api/v1/models?type=embedding",
            ):
                return 0
            if method == "POST" and path == base:
                return 16384
        raise EdgeError("rc2_edge_denied")

    def _headers(self, scope: Scope) -> tuple[str, str, str, int]:
        raw = scope.get("headers", [])
        if len(raw) > 64 or sum(len(k) + len(v) for k, v in raw) > 16384:
            raise EdgeError("rc2_edge_denied")
        headers: dict[str, list[str]] = {}
        try:
            for key, value in raw:
                name, text = key.decode("ascii").lower(), value.decode("ascii")
                if any(ord(c) < 32 or ord(c) > 126 for c in name + text):
                    raise ValueError
                headers.setdefault(name, []).append(text)
            if any(
                len(headers.get(name, [])) != 1
                for name in ("host", "authorization", "content-type")
            ):
                raise ValueError
            if (
                headers["host"][0] != self.host
                or "transfer-encoding" in headers
                or headers.get("content-encoding", ["identity"]) != ["identity"]
                or len(headers.get("content-length", [])) > 1
            ):
                raise ValueError
            authorization, content_type = headers["authorization"][0], headers["content-type"][0]
            token = authorization.removeprefix("Bearer ")
            if (
                not authorization.startswith("Bearer ")
                or not 1 <= len(token) <= 8192
                or any(not 33 <= ord(c) <= 126 for c in token)
            ):
                raise ValueError
            length = headers.get("content-length", ["0"])[0]
            if re.fullmatch(r"0|[1-9][0-9]{0,7}", length) is None:
                raise ValueError
            raw_path = scope["raw_path"].decode("ascii")
            query = scope.get("query_string", b"").decode("ascii")
            if raw_path != scope["path"] or "%" in raw_path + query or "\\" in raw_path + query:
                raise ValueError
            return (
                raw_path + ("?" + query if query else ""),
                content_type,
                authorization,
                int(length),
            )
        except (KeyError, ValueError, UnicodeError):
            raise EdgeError("rc2_edge_denied") from None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            while True:
                event = await receive()
                if event["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif event["type"] == "lifespan.shutdown":
                    await send({"type": "lifespan.shutdown.complete"})
                    return
        status, body = 403, b'{"code":"rc2_edge_denied"}'
        try:
            if scope["type"] != "http" or scope.get("scheme") != "https":
                raise EdgeError("rc2_edge_denied")
            path, content_type, authorization, length = self._headers(scope)
            limit = self._limit(scope["method"], path, content_type)
            if length > limit or (limit > 0 and length == 0):
                raise EdgeError("rc2_edge_denied")
            expires = time.monotonic() + 20.0
            async with asyncio.timeout(20.0):
                data = bytearray()
                while True:
                    event = await receive()
                    if event["type"] != "http.request":
                        raise EdgeError("rc2_edge_unverified")
                    data.extend(event.get("body", b""))
                    if len(data) > length:
                        raise EdgeError("rc2_edge_denied")
                    if not event.get("more_body", False):
                        break
                if len(data) != length:
                    raise EdgeError("rc2_edge_denied")
                if scope["method"] == "DELETE" and not normal_request_allowed(
                    Rc2WireRequest("DELETE", path, bytes(data), content_type)
                ):
                    raise EdgeError("rc2_edge_denied")
                request = _Request(scope["method"], path, content_type, bytes(data), authorization)
                async with self._slot:
                    body = await asyncio.to_thread(_forward, request, expires)
                status = 200
        except EdgeError as error:
            if str(error) != "rc2_edge_denied":
                status, body = 503, b'{"code":"rc2_edge_unverified"}'
        except Exception:
            status, body = 503, b'{"code":"rc2_edge_unverified"}'
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"cache-control", b"no-store"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
