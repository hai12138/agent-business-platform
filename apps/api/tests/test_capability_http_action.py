import json
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen
from uuid import UUID, uuid4

import pytest

from agent_platform_api.capability.contracts import (
    CapabilityContract,
    ProviderReference,
    ResultVerification,
    ValueSchema,
)
from agent_platform_api.capability.provider import ProviderRequest
from agent_platform_api.integrations.credentials import CredentialMaterial
from agent_platform_api.integrations.rest import RestBinding, RestProvider


@pytest.fixture
def action_server() -> Iterator[str]:
    applied: dict[str, object] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def respond(self, status: int, body: object) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self.respond(200, {"effects": len(applied)})

        def do_POST(self) -> None:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
            if self.headers.get("Authorization") != "Bearer synthetic-provider-only":
                self.respond(401, {"verified": False})
                return
            key = self.headers.get("Idempotency-Key", "")
            applied.setdefault(key, data)
            self.respond(503 if self.path == "/uncertain" else 200, {"verified": True})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class SyntheticCredentials:
    def resolve(self, credential_id: UUID, environment: str) -> CredentialMaterial:
        return CredentialMaterial(bearer_token="synthetic-provider-only")


@pytest.mark.parametrize(
    "path, outcome", [("/apply", "response"), ("/uncertain", "result_unknown")]
)
def test_http_action_applies_external_effect_without_equating_transport_to_success(
    action_server: str,
    path: str,
    outcome: str,
) -> None:
    source, binding_id, credential = uuid4(), uuid4(), uuid4()
    contract = CapabilityContract(
        kind="Action",
        semantics="Register one external effect",
        side_effect="external_write",
        risk="high",
        classification="Internal",
        authorization_action="action",
        provider=ProviderReference(source_id=source, binding_id=binding_id, revision=1),
        environment="TEST",
        input_schema=ValueSchema(type="object"),
        output_schema=ValueSchema(
            type="object",
            properties={"verified": ValueSchema(type="boolean")},
            required=("verified",),
        ),
        intent="sync",
        idempotency="provider_key",
        timeout_seconds=2,
        verification=ResultVerification(field_path=("verified",), expected=True),
    )
    binding = RestBinding(
        id=binding_id,
        revision=1,
        source_id=source,
        environment="TEST",
        origin=action_server,
        path=path,
        method="POST",
        approved_addresses=("127.0.0.1",),
        authentication="bearer",
        credential_ref=credential,
    )
    provider = RestProvider(binding, SyntheticCredentials())
    request = ProviderRequest(
        invocation_id=uuid4(), trace_id=uuid4(), idempotency_key="effect-1", input={}
    )
    result = provider.execute(contract, request)
    assert result.outcome == outcome
    with urlopen(action_server + "/state", timeout=2) as response:
        assert json.load(response) == {"effects": 1}
    # Provider-side idempotency is observable through its public HTTP state, not mocked calls.
    assert provider.execute(contract, request).outcome == outcome
    with urlopen(action_server + "/state", timeout=2) as response:
        assert json.load(response) == {"effects": 1}
