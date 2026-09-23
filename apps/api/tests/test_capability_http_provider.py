import json
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

import pytest
from capability_fixtures import query_contract

from agent_platform_api.capability.provider import ProviderRequest
from agent_platform_api.integrations.rest import RestBinding, RestProvider


@pytest.fixture
def controlled_http_source() -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            body = json.dumps({"available": 7}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_real_http_query_uses_exact_binding_and_validates_result(
    controlled_http_source: str,
) -> None:
    from agent_platform_api.capability.contracts import ValueSchema

    contract = query_contract(uuid4()).model_copy(
        update={
            "output_schema": ValueSchema(
                type="object",
                properties={"available": ValueSchema(type="integer")},
                required=("available",),
            ),
        }
    )
    binding = RestBinding(
        id=contract.provider.binding_id,
        revision=1,
        source_id=contract.provider.source_id,
        environment="TEST",
        origin=controlled_http_source,
        path="/inventory",
        method="GET",
        approved_addresses=("127.0.0.1",),
    )
    provider = RestProvider(binding)
    request = ProviderRequest(
        invocation_id=uuid4(), trace_id=uuid4(), idempotency_key="lookup-1", input={}
    )
    result = provider.execute(contract, request)
    assert result.outcome == "response"
    assert result.output == {"available": 7}
    wrong = contract.model_copy(update={"environment": "PROD"})
    assert provider.execute(wrong, request).code == "binding_mismatch"


def test_real_http_response_mapping_precedes_closed_output_validation(
    controlled_http_source: str,
) -> None:
    from agent_platform_api.capability.contracts import ValueSchema
    from agent_platform_api.capability.mapping import FieldMapping, MappingDefinition

    contract = query_contract(uuid4()).model_copy(
        update={
            "output_schema": ValueSchema(
                type="object",
                properties={"inventoryCount": ValueSchema(type="integer")},
                required=("inventoryCount",),
            ),
        }
    )
    binding = RestBinding(
        id=contract.provider.binding_id,
        revision=1,
        source_id=contract.provider.source_id,
        environment="TEST",
        origin=controlled_http_source,
        path="/inventory",
        approved_addresses=("127.0.0.1",),
        response_mapping=MappingDefinition(
            fields=(FieldMapping(source=("available",), target="inventoryCount"),)
        ),
    )
    result = RestProvider(binding).execute(
        contract,
        ProviderRequest(
            invocation_id=uuid4(),
            trace_id=uuid4(),
            idempotency_key="mapped-query",
            input={},
        ),
    )
    assert result.outcome == "response"
    assert result.output == {"inventoryCount": 7}
