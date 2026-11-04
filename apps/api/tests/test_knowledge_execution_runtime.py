from dataclasses import replace
from unittest.mock import Mock

import pytest
from test_content_live_runtime import graph as graph
from test_content_live_runtime import no_io as no_io
from test_knowledge_execution_authority import Fixture

from agent_platform_api.content.execution_runtime import (
    NormalKnowledgeRuntimeConfiguration,
    install_normal_knowledge_execution,
)
from agent_platform_api.content.live_runtime import install_content_live_runtime
from agent_platform_api.content_provider.domain import sha


def test_installer_composes_without_io_and_keeps_same_retained_listeners(graph):
    previous = install_content_live_runtime(graph.app, graph.config, graph.access)
    secret = Mock(side_effect=AssertionError("engine token read during construction"))
    configuration = NormalKnowledgeRuntimeConfiguration(
        installed=Fixture().installed,
        broker_token_sha256=sha(b"synthetic-normal"),
        engine_endpoint=graph.config.target.endpoint,
        engine_token=secret,
        tls_context=graph.config.tls_context,
    )
    from agent_platform_api.agent.knowledge import ConfiguredAgentKnowledge
    from agent_platform_api.agent.online_knowledge import OnlineAgentKnowledge
    port = ConfiguredAgentKnowledge(Mock())
    graph.app.state.agent_knowledge = port
    retained_consumer = Mock(knowledge=port)
    routes = list(graph.app.routes)
    runtime = install_normal_knowledge_execution(graph.app, configuration)
    current = graph.app.state.content_live_runtime
    assert current.composition is previous.composition
    assert current.broker_app is not previous.broker_app
    assert graph.app.routes == routes
    assert graph.app.state.agent_knowledge is retained_consumer.knowledge
    assert isinstance(port.delegate, OnlineAgentKnowledge)
    assert runtime.worker._thread is None
    assert runtime.processor.repository is runtime.publications.repository
    assert runtime.service.authority is runtime.broker.authority
    assert runtime.worker.start in graph.app.router.on_startup
    assert runtime.worker.stop in graph.app.router.on_shutdown
    assert [getattr(r, "path", None) for r in current.broker_app.routes] == ["/v1/embeddings"]
    secret.assert_not_called()
    graph.store.assert_not_called()
    with pytest.raises(ValueError, match="runtime_configuration"):
        install_normal_knowledge_execution(graph.app, configuration)


def test_mismatched_endpoint_does_not_partially_install(graph):
    previous = install_content_live_runtime(graph.app, graph.config, graph.access)
    configuration = NormalKnowledgeRuntimeConfiguration(
        installed=Fixture().installed,
        broker_token_sha256=sha(b"synthetic-normal"),
        engine_endpoint="https://localhost:18449",
        engine_token=Mock(),
        tls_context=graph.config.tls_context,
    )
    with pytest.raises(ValueError):
        install_normal_knowledge_execution(graph.app, configuration)
    assert graph.app.state.content_live_runtime is previous
    assert not hasattr(graph.app.state, "knowledge_execution_service")
    assert not graph.app.router.on_startup


def test_existing_explicit_runtime_configuration_can_install_normal_graph_without_launch(graph):
    normal = NormalKnowledgeRuntimeConfiguration(
        installed=Fixture().installed,
        broker_token_sha256=sha(b"synthetic-normal"),
        engine_endpoint=graph.config.target.endpoint,
        engine_token=Mock(),
        tls_context=graph.config.tls_context,
    )
    runtime = install_content_live_runtime(
        graph.app, replace(graph.config, normal=normal), graph.access
    )
    assert runtime is graph.app.state.content_live_runtime
    assert runtime.normal_broker_app is not None
    assert graph.app.state.knowledge_execution_runtime.worker._thread is None
    normal.engine_token.assert_not_called()
