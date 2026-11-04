from unittest.mock import Mock
from uuid import uuid4

from test_model_credential_ingress import request

from agent_platform_api.content.execution_broker import NormalKnowledgeBroker
from agent_platform_api.content.execution_runtime import CombinedKnowledgeBroker
from agent_platform_api.content_provider.domain import BrokerError, sha
from agent_platform_api.content_provider.g_service import GWorkloadBroker
from agent_platform_api.content_provider.http import create_broker_app


def test_normal_broker_failure_never_falls_back_to_retained_budget():
    normal = Mock(spec=NormalKnowledgeBroker)
    normal.engine_id, normal.token_sha256 = uuid4(), sha(b"synthetic-normal")
    normal.execute.side_effect = BrokerError("content_provider_unknown")
    retained = Mock(spec=GWorkloadBroker)
    retained.workloads = Mock()
    combined = CombinedKnowledgeBroker(normal, retained)
    app = create_broker_app(combined, combined)
    status, body, _, _ = request(
        app,
        path="/v1/embeddings",
        chunks=(b'{"model":"normal","input":["text"]}',),
        token="synthetic-normal",
    )
    assert status == 503 and body["code"] == "content_provider_unknown"
    normal.execute.assert_called_once()
    retained.execute.assert_not_called()
    retained.workloads.workload_for_token.assert_not_called()


def test_retained_identity_and_broker_still_own_old_transport_token():
    normal = Mock(spec=NormalKnowledgeBroker)
    normal.engine_id, normal.token_sha256 = uuid4(), sha(b"synthetic-normal")
    retained = Mock(spec=GWorkloadBroker)
    retained.workloads = Mock()
    retained.workloads.workload_for_token.return_value.engine_instance = uuid4()
    retained.execute.return_value = b'{"old":"retained"}'
    combined = CombinedKnowledgeBroker(normal, retained)
    status, body, _, _ = request(
        create_broker_app(combined, combined),
        path="/v1/embeddings",
        chunks=(b"{}",),
        token="s" * 43,
    )
    assert status == 200 and body == {"old": "retained"}
    retained.execute.assert_called_once()
    normal.execute.assert_not_called()
