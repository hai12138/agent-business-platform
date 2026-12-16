"""Current-local normal rc2 transport; original finite-qualification transport is unchanged."""

import ipaddress
import re
import socket
import ssl
from collections.abc import Callable
from urllib.parse import urlsplit

from pydantic import SecretStr

from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_execution.deadline import NetworkDeadline

from .domain import KnowledgeEngineError
from .origins import LOCAL_HOST, address_allowed, host_allowed
from .rc2_codec import Rc2WireRequest, Rc2WireResponse
from .rc2_provisioning import ProvisioningPlan, ProvisioningRequest
from .rc2_transport import _LocalConnection

_ID = r"[A-Za-z0-9_-]{1,128}"
_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_READS = (
    re.compile(
        rf"/api/v1/datasets/{_ID}/documents/{_ID}/chunks\?page=([1-9]|[1-4][0-9]|50)&page_size=20"
    ),
    re.compile(rf"/api/v1/datasets/{_ID}/documents\?id={_ID}&page=1&page_size=1"),
    re.compile(
        rf"/api/v1/datasets/{_ID}/documents\?name=file-[0-9a-f]{{32}}\.txt&page=1&page_size=2"
    ),
    re.compile(rf"/api/v1/datasets\?name=knowledge-command-{_UUID}&page=1&page_size=2"),
)


def normal_read_allowed(path: str) -> bool:
    return any(rule.fullmatch(path) is not None for rule in _READS)


def normal_request_allowed(request: Rc2WireRequest) -> bool:
    if not isinstance(request, Rc2WireRequest) or type(request.body) is not bytes:
        return False
    if request.method == "GET":
        return (
            not request.body
            and request.content_type == "application/json"
            and normal_read_allowed(request.path)
        )
    if request.method == "DELETE":
        # One shape only: remove one document from one dataset (CR-KNOWLEDGE-DOCUMENT-DELETE).
        return (
            request.content_type == "application/json"
            and re.fullmatch(rf"/api/v1/datasets/{_ID}/documents", request.path) is not None
            and re.fullmatch(rb'\{"ids":\["' + _ID.encode() + rb'"\]\}', request.body) is not None
        )
    if request.method != "POST":
        return False
    if request.content_type == "application/json":
        return (
            0 < len(request.body) <= 65536
            and re.fullmatch(rf"/api/v1/(?:datasets|retrieval|datasets/{_ID}/chunks)", request.path)
            is not None
        )
    return (
        0 < len(request.body) <= 2 * 1024 * 1024 + 65536
        and re.fullmatch(rf"/api/v1/datasets/{_ID}/documents", request.path) is not None
        and re.fullmatch(r"multipart/form-data; boundary=rc2-[0-9a-f]{64}", request.content_type)
        is not None
    )


class NormalRc2Transport:
    def __init__(
        self,
        endpoint: str,
        resolve_token: Callable[[], SecretStr],
        *,
        context: ssl.SSLContext | None = None,
    ) -> None:
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme != "https"
            or not host_allowed(parsed.hostname)
            or parsed.port is None
            or endpoint != f"https://{parsed.hostname}:{parsed.port}"
            or not 1 <= parsed.port <= 65535
        ):
            raise KnowledgeEngineError("rc2_destination_denied")
        context = context or ssl.create_default_context()
        if (
            not context.check_hostname
            or context.verify_mode != ssl.CERT_REQUIRED
            or context.minimum_version < ssl.TLSVersion.TLSv1_2
        ):
            raise KnowledgeEngineError("rc2_tls_required")
        self.port, self.context, self.resolve_token = parsed.port, context, resolve_token
        self.host = parsed.hostname or LOCAL_HOST

    def send(self, request: Rc2WireRequest, *, current: Callable[[], None]) -> Rc2WireResponse:
        """current binds this request to a committed normal command/claim, or a readback."""
        require_standalone_dispatch()
        if not normal_request_allowed(request):
            raise KnowledgeEngineError("rc2_wire_request_denied")
        return self._send(request, current=current)

    def provision(
        self, plan: ProvisioningPlan, request: ProvisioningRequest, *, current: Callable[[], None]
    ) -> Rc2WireResponse:
        """Explicit operator use of the selected provisioning codec, never a knowledge command.

        The operator owns durable once-only create intent and keeps secret-bearing readbacks
        ephemeral. No caller can reach this method through the ordinary knowledge HTTP routes.
        """
        require_standalone_dispatch()
        plan.validate()
        base = f"/api/v1/providers/{plan.provider_id}/instances"
        detail = base + "/" + plan.instance_name
        if not (
            request.method == "GET"
            and not request.body
            and request.path in (base, detail, detail + "/models", "/api/v1/models?type=embedding")
            or request.method == "POST"
            and request.path == base
            and 0 < len(request.body) <= 16384
        ):
            raise KnowledgeEngineError("rc2_provisioning_plan_denied")
        return self._send(
            Rc2WireRequest(request.method, request.path, request.body), current=current
        )

    def _send(self, request: Rc2WireRequest, *, current: Callable[[], None]) -> Rc2WireResponse:
        current()
        deadline = NetworkDeadline(20)
        connection = None
        try:
            rows = deadline.resolve(
                lambda: socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)
            )
            addresses = {str(ipaddress.ip_address(row[4][0])) for row in rows}
            if not addresses or any(
                not address_allowed(self.host, address) for address in addresses
            ):
                raise KnowledgeEngineError("rc2_destination_denied")
            connection = _LocalConnection(
                self.port, sorted(addresses)[0], deadline, self.context, self.host
            )
            connection.connect()
            token = self.resolve_token().get_secret_value()
            if not token or len(token) > 8192 or any(not 33 <= ord(char) <= 126 for char in token):
                raise KnowledgeEngineError("rc2_credential_unavailable")
            current()
            deadline.remaining()
            connection.request(
                request.method,
                request.path,
                body=request.body or None,
                headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/json",
                    "Content-Type": request.content_type,
                    "Connection": "close",
                },
            )
            del token
            response = connection.getresponse()
            if (
                response.status != 200
                or response.getheader("Content-Encoding", "identity") != "identity"
                or response.getheader("Content-Type", "").split(";", 1)[0].strip()
                != "application/json"
            ):
                raise KnowledgeEngineError("rc2_response_unverified")
            content = response.read(1048577)
            deadline.remaining()
            if not content or len(content) > 1048576:
                raise KnowledgeEngineError("rc2_response_unverified")
            # Preserve a received response for the command journal before later read authorization.
            return Rc2WireResponse(200, content)
        except Exception:
            raise KnowledgeEngineError("rc2_transport_unverified") from None
        finally:
            if connection is not None:
                connection.close()
            deadline.close()
