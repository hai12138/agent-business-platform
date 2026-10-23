import asyncio
from contextlib import nullcontext
from unittest.mock import Mock
from uuid import uuid4

import pytest

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.resource_context import (
    current_resource_context,
    modeling_resource_context,
)
from agent_platform_api.business.service import ModelingService
from agent_platform_api.events.context import event_context


def application():
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    access = Mock(spec=AccessApplication)
    access.current_subject.return_value = actor
    return ModelingApplication(access, Mock(spec=ModelingService)), actor


def test_authorized_business_callback_and_nested_create_reset():
    app, actor = application()
    business = uuid4()
    assert current_resource_context() is None
    with event_context(actor_id=actor.id, actor_kind="human", trace_id=uuid4()):
        def inspect(_actor, trace):
            context = current_resource_context()
            assert context and context.business_id == business and context.actor_id == actor.id
            assert context.trace_id == trace
            assert app.perform("create", None, lambda *_: current_resource_context()) is None
            assert current_resource_context() == context
            return context
        result = app.perform("read", business, inspect)
        assert result.business_id == business
        assert current_resource_context() is None
    app.access.require.assert_called()


def test_denied_or_service_never_enters_context_and_exception_clears():
    app, actor = application()
    action = Mock()
    app.access.require.side_effect = AccessDeniedError()
    with event_context(actor_id=actor.id, actor_kind="human", trace_id=uuid4()):
        with pytest.raises(AccessDeniedError):
            app.perform("read", uuid4(), action)
        action.assert_not_called()
        assert current_resource_context() is None
        app.access.require.side_effect = None
        with pytest.raises(RuntimeError):
            app.perform("read", uuid4(), Mock(side_effect=RuntimeError("bounded")))
        assert current_resource_context() is None
        app.access.current_subject.return_value = Subject(actor.id, SubjectKind.SERVICE)
        with pytest.raises(AccessDeniedError):
            app.perform("read", uuid4(), action)
        action.assert_not_called()


def test_unattributed_or_replaced_identity_cannot_read_context():
    actor = uuid4()
    with modeling_resource_context(uuid4(), actor, uuid4()):
        assert current_resource_context() is None
        for identity, kind in [(uuid4(), "human"), (actor, "service")]:
            with event_context(actor_id=identity, actor_kind=kind, trace_id=uuid4()):
                assert current_resource_context() is None
        with event_context(actor_id=actor, actor_kind="human", trace_id=uuid4()):
            assert current_resource_context() is not None
    assert current_resource_context() is None


def test_analyst_uses_owned_conversations_business_not_conversation_id():
    app, actor = application()
    repository = Mock()
    repository.transaction.side_effect = nullcontext
    conversation = Mock(id=uuid4(), business_id=uuid4(), owner_id=actor.id)
    repository.get.return_value = conversation
    analyst = AnalystApplication(app, repository)
    with event_context(actor_id=actor.id, actor_kind="human", trace_id=uuid4()):
        scope = analyst._perform(conversation.id, "read", lambda *_: current_resource_context())
        assert scope and scope.business_id == conversation.business_id
        assert scope.business_id != conversation.id
        conversation.owner_id = uuid4()
        with pytest.raises(AccessDeniedError):
            analyst._perform(conversation.id, "read", lambda *_: current_resource_context())
        assert current_resource_context() is None


def test_concurrent_tasks_and_nested_scopes_keep_separate_businesses():
    async def run():
        async def one():
            actor, business = uuid4(), uuid4()
            with (
                event_context(actor_id=actor, actor_kind="human", trace_id=uuid4()),
                modeling_resource_context(business, actor, uuid4()),
            ):
                await asyncio.sleep(0)
                current = current_resource_context()
                assert current and current.business_id == business and current.actor_id == actor
                with modeling_resource_context(uuid4(), actor, uuid4()):
                    assert current_resource_context() != current
                assert current_resource_context() == current
            assert current_resource_context() is None
            return business
        result = await asyncio.gather(one(), one())
        assert result[0] != result[1]
    asyncio.run(run())
