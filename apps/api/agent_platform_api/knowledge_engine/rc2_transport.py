"""Explicit local TEST rc2 HTTPS transport; no factory, environment, retries or admission.

Only trusted composition supplies current checks and an engine token resolver. Provider
credentials do not enter this transport. The caller must commit its exact command/operation
before calling, and its current check must bind that durable identity to the request digest.
"""

import http.client
import ipaddress
import re
import socket
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

from pydantic import SecretStr

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content.live_domain import LiveQualification
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_execution.deadline import NetworkDeadline

from .domain import KnowledgeEngineError
from .origins import LOCAL_HOST, address_allowed, host_allowed
from .rc2_codec import Rc2WireRequest, Rc2WireResponse

_ID = r"[A-Za-z0-9_-]{1,128}"
_WRITE = re.compile(rf"/api/v1/(?:retrieval|datasets|datasets/{_ID}/(?:documents|chunks))")
_READ = re.compile(rf"/api/v1/datasets/{_ID}/documents/{_ID}/chunks\?page=1&page_size=20")


@dataclass(frozen=True)
class LocalRc2Target:
    endpoint: str
    profile: ExactConfigurationReference
    engine_qualification: ExactConfigurationReference
    egress: ExactConfigurationReference

    def host(self) -> str:
        return urlsplit(self.endpoint).hostname or LOCAL_HOST

    def port(self) -> int:
        try:
            target = urlsplit(self.endpoint)
            if (
                target.scheme != "https"
                or not host_allowed(target.hostname)
                or target.username is not None
                or target.password is not None
                or target.path not in ("", "/")
                or target.query
                or target.fragment
                or target.port is None
                or not 1 <= target.port <= 65535
                or self.endpoint != f"https://{target.hostname}:{target.port}"
            ):
                raise ValueError
            return target.port
        except (ValueError, TypeError):
            raise KnowledgeEngineError("rc2_destination_denied") from None


class _LocalConnection(http.client.HTTPSConnection):
    def __init__(
        self,
        port: int,
        address: str,
        deadline: NetworkDeadline,
        context: ssl.SSLContext,
        host: str = LOCAL_HOST,
    ) -> None:
        if not address_allowed(host, address):
            raise KnowledgeEngineError("rc2_destination_denied")
        super().__init__(host, port, timeout=deadline.remaining(), context=context)
        self.address, self.deadline, self.context, self.server_name = (
            address,
            deadline,
            context,
            host,
        )

    def connect(self) -> None:
        if getattr(self, "_tunnel_host", None) is not None:
            raise KnowledgeEngineError("rc2_destination_denied")
        raw = socket.create_connection((self.address, self.port), self.deadline.remaining())
        try:
            self.deadline.track(raw)
            if str(ipaddress.ip_address(raw.getpeername()[0])) != self.address:
                raise KnowledgeEngineError("rc2_destination_denied")
            self.sock = self.context.wrap_socket(
                raw, server_hostname=self.server_name, do_handshake_on_connect=False
            )
            self.deadline.track(self.sock)
            self.sock.do_handshake()
            self.deadline.remaining()
        except BaseException:
            raw.close()
            raise


class LocalRc2HttpsTransport:
    """One socket/request, normal hostname TLS, bounded response and wall-clock lifetime."""

    def __init__(
        self,
        target: LocalRc2Target,
        current: Callable[[Rc2WireRequest, LiveQualification], None],
        resolve_engine_token: Callable[[LiveQualification], SecretStr],
        *,
        context: ssl.SSLContext | None = None,
    ) -> None:
        target.port()
        context = context or ssl.create_default_context()
        if (
            context.check_hostname is not True
            or context.verify_mode != ssl.CERT_REQUIRED
            or context.minimum_version < ssl.TLSVersion.TLSv1_2
        ):
            raise KnowledgeEngineError("rc2_tls_required")
        self.target, self.current = target, current
        self.resolve_engine_token, self.context = resolve_engine_token, context

    def _current(self, request: Rc2WireRequest, qualification: LiveQualification) -> None:
        material = qualification.material
        if (
            material.profile.reference() != self.target.profile
            or material.engine_qualification != self.target.engine_qualification
            or material.egress != self.target.egress
            or not material.issued_at <= datetime.now(UTC) < material.expires_at
        ):
            raise KnowledgeEngineError("rc2_target_evidence_changed")
        self.current(request, qualification)

    def send(self, request: Rc2WireRequest, qualification: LiveQualification) -> Rc2WireResponse:
        require_standalone_dispatch()
        qualification = LiveQualification.model_validate(qualification.model_dump())
        if not isinstance(request, Rc2WireRequest) or type(request.body) is not bytes:
            raise KnowledgeEngineError("rc2_wire_request_denied")
        allowed_get = (
            request.method == "GET"
            and not request.body
            and _READ.fullmatch(request.path) is not None
            and request.content_type == "application/json"
        )
        allowed_json = (
            request.method == "POST"
            and 0 < len(request.body) <= 65536
            and _WRITE.fullmatch(request.path) is not None
            and not request.path.endswith("/documents")
            and request.content_type == "application/json"
        )
        if not (allowed_get or allowed_json or self._multipart(request)):
            raise KnowledgeEngineError("rc2_wire_request_denied")
        self._current(request, qualification)
        deadline = NetworkDeadline(
            min(20.0, (qualification.material.expires_at - datetime.now(UTC)).total_seconds())
        )
        connection = None
        try:
            port = self.target.port()
            host = self.target.host()
            rows = deadline.resolve(lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
            addresses = {str(ipaddress.ip_address(row[4][0])) for row in rows}
            if not addresses or any(not address_allowed(host, a) for a in addresses):
                raise KnowledgeEngineError("rc2_destination_denied")
            connection = _LocalConnection(port, sorted(addresses)[0], deadline, self.context, host)
            connection.connect()
            self._current(request, qualification)
            token = self.resolve_engine_token(qualification).get_secret_value()
            if not token or len(token) > 8192 or any(not 33 <= ord(c) <= 126 for c in token):
                raise KnowledgeEngineError("rc2_credential_unavailable")
            self._current(request, qualification)
            deadline.remaining()
            connection.request(
                request.method,
                request.path,
                body=request.body or None,
                headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/json",
                    "Content-Type": request.content_type,
                },
            )
            del token
            response = connection.getresponse()
            data = response.read(1_048_577)
            deadline.remaining()
            if response.status != 200 or len(data) > 1_048_576:
                raise KnowledgeEngineError("rc2_response_unverified")
            self._current(request, qualification)
            return Rc2WireResponse(200, data)
        except Exception:
            # No raw credential, endpoint/response or provider error chain crosses this boundary.
            raise KnowledgeEngineError("rc2_transport_unverified") from None
        finally:
            if connection is not None:
                connection.close()
            deadline.close()

    @staticmethod
    def _multipart(request: Rc2WireRequest) -> bool:
        return (
            isinstance(request, Rc2WireRequest)
            and request.method == "POST"
            and re.fullmatch(rf"/api/v1/datasets/{_ID}/documents", request.path) is not None
            and type(request.body) is bytes
            and 0 < len(request.body) <= 2 * 1024 * 1024 + 65536
            and re.fullmatch(
                r"multipart/form-data; boundary=rc2-[0-9a-f]{64}", request.content_type
            )
            is not None
        )
