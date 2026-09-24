from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.authorization import AgentAuthorization
from agent_platform_api.agent.publication import BusinessPublicationService, CapabilityMapping
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.proposals import Interview
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.publication_migrations import PublicationMigrationRunner
from agent_platform_api.persistence.publication_repository import PostgresPublicationRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def publication_database(runtime_database: str) -> Iterator[str]:
    runner = PublicationMigrationRunner(runtime_database)
    runner.up()
    try:
        yield runtime_database
    finally:
        runner.down()


def test_frozen_candidate_persists_but_cannot_publish_without_execution_evidence(
    publication_database: str,
) -> None:
    dsn = publication_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    user = identities.create_platform_user()
    identities.register_identity_provider(
        name="Publication fixture", issuer="https://publication.example.test"
    )
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://publication.example.test", subject="author"
    )
    access = PostgresAccessRepository(dsn)
    access.bootstrap(user.id, trusted_issuer="https://publication.example.test")
    roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    role = roles.create_role(code="reader", name="Business reader")
    versions = PostgresBusinessRepository(dsn)
    modeling = ModelingService(versions, catalog=PostgresModelingResourceCatalog(dsn))
    business = modeling.create(
        Blueprint.model_validate(
            {
                **structurally_ready_blueprint().model_dump(),
                "schema_version": "4",
                "runtime_definition": {},
            }
        ),
        actor_id=user.id,
        trace_id=uuid4(),
    )
    capability_id = uuid4()
    proposal = modeling.propose(
        business.id,
        1,
        Interview.model_validate(
            {
                "statement": "Explicit business query",
                "operations": [
                    {
                        "kind": "set_capabilities",
                        "value": [
                            {
                                "id": str(capability_id),
                                "version": "1",
                                "name": "Current work",
                                "kind": "Query",
                                "semantics": "Query exact-version instances",
                                "side_effects": "None",
                                "intent": "sync",
                                "authorization_requirement": {
                                    "resource_type": "business_capability",
                                    "action": "query",
                                    "scope": "all",
                                    "any_of_roles": [
                                        {
                                            "resource_id": str(role.id),
                                            "version": role.updated_at.isoformat(),
                                        }
                                    ],
                                },
                            }
                        ],
                    }
                ],
            }
        ),
        actor_id=user.id,
        trace_id=uuid4(),
    )
    accepted = modeling.confirm(business.id, proposal.id, 1, actor_id=user.id, trace_id=uuid4())
    version = modeling.freeze(business.id, accepted.revision, actor_id=user.id, trace_id=uuid4())
    authority = AgentAuthorization(
        access, PostgresPrincipalDirectory(dsn), AuthorizationService(CasbinAuthorizationEngine())
    )
    repository = PostgresPublicationRepository(dsn)
    service = BusinessPublicationService(repository, modeling, authority)
    subject = Subject(user.id, SubjectKind.HUMAN)
    mapping = CapabilityMapping(
        business_id=business.id,
        business_version_id=version.id,
        capability_id=capability_id,
        operation="instances",
    )
    with pytest.raises(AccessDeniedError):
        service.prepare(mapping, subject=subject, trace_id=uuid4())
    platform_roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    publisher = platform_roles.create_role(code="publisher", name="Explicit TEST publisher")
    platform_roles.assign_user(publisher.id, user.id)
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        publisher.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                publisher.id,
                PermissionDomain.PLATFORM,
                action,
                "business_publication",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("test", "publish", "read", "disable")
        ),
        expected_version=access.policy_snapshot().version,
        actor_id=user.id,
    )
    candidate = service.prepare(mapping, subject=subject, trace_id=uuid4())
    assert candidate.business_hash == version.integrity_hash
    assert candidate.declaration.id == capability_id
    assert service.prepare(mapping, subject=subject, trace_id=uuid4()) == candidate
    assert PostgresPublicationRepository(dsn).candidate(candidate.id) == candidate
    unrelated = modeling.create(structurally_ready_blueprint(), actor_id=user.id, trace_id=uuid4())
    forged_parent = candidate.model_copy(
        update={
            "id": uuid4(),
            "digest": "a" * 64,
            "mapping": mapping.model_copy(update={"business_id": unrelated.id}),
        }
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        repository.add_candidate(forged_parent, uuid4())
    assert repository.find_candidate(forged_parent.digest) is None
    with pytest.raises(ValueError, match="passing_execution_evidence_required"):
        service.publish(candidate.id, subject=subject, trace_id=uuid4())
    assert repository.publications() == ()
    assert len(repository.events(candidate.id)) == 1
    assert modeling.version(business.id, version.id) == version
    from agent_platform_api.agent.authorization import BusinessCapabilityAuthorization
    from agent_platform_api.agent.testing import BusinessCapabilityTesting
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
    from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
    from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
    from agent_platform_api.persistence.task_repository import PostgresTaskRepository
    from agent_platform_api.runtime.authorization import RuntimeAuthorization
    from agent_platform_api.runtime.queries import RuntimeQueries
    from agent_platform_api.runtime.task_action_service import TaskActionService
    from agent_platform_api.runtime.task_service import HumanTaskService

    query = RuntimeQueries(
        TaskActionService(
            HumanTaskService(
                PostgresTaskRepository(dsn),
                PostgresRuntimeRepository(dsn),
                versions,
                PostgresRuntimePeople(dsn),
                RuntimeAuthorization(
                    access,
                    PostgresPrincipalDirectory(dsn),
                    AuthorizationService(CasbinAuthorizationEngine()),
                ),
            ),
            PostgresTaskCommandRepository(dsn),
        )
    )
    testing = BusinessCapabilityTesting(
        service,
        query,
        BusinessCapabilityAuthorization(
            access,
            PostgresPrincipalDirectory(dsn),
            AuthorizationService(CasbinAuthorizationEngine()),
        ),
    )
    with pytest.raises(AccessDeniedError):
        testing.query(candidate.id, subject=subject, trace_id=uuid4())
    roles.assign_user(role.id, user.id)
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        role.id,
        (
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.BUSINESS,
                "query",
                "business_capability",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=business.id,
                business_version_id=version.id,
            ),
        ),
        expected_version=access.policy_snapshot().version,
        actor_id=user.id,
    )
    tested = testing.query(candidate.id, subject=subject, trace_id=uuid4())
    assert tested.state == "passed"
    assert tested.digest == candidate.digest
    published = service.publish(candidate.id, subject=subject, trace_id=uuid4())
    assert published.test_id == tested.id
    assert service.publish(candidate.id, subject=subject, trace_id=uuid4()) == published
    assert repository.publications() == (published,)
    assert service.resolve_available(published.id) == candidate
    with psycopg.connect(dsn) as connection:
        connection.execute(
            "ALTER TABLE platform_publication.outbox ADD CONSTRAINT reject_disable_test "
            "CHECK (payload->>'operation' <> 'capability.disabled') NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            service.disable(published.id, subject=subject, trace_id=uuid4())
        assert repository.publication(published.id) == published
        assert len(repository.events(candidate.id)) == 3
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute(
                "ALTER TABLE platform_publication.outbox DROP CONSTRAINT reject_disable_test"
            )
    roles.set_role_status(role.id, RoleStatus.DISABLED)
    with pytest.raises(ValueError, match="authoritative_dependencies_required"):
        service.resolve_available(published.id)
    with pytest.raises(ValueError, match="authoritative_dependencies_required"):
        service.publish(candidate.id, subject=subject, trace_id=uuid4())
    disabled = service.disable(published.id, subject=subject, trace_id=uuid4())
    assert not disabled.enabled and disabled.revision == 2
    assert service.disable(published.id, subject=subject, trace_id=uuid4()) == disabled
    with pytest.raises(ValueError, match="publication_disabled"):
        service.resolve_available(published.id)
    assert repository.candidate(candidate.id) == candidate
    assert modeling.version(business.id, version.id) == version
    assert [event.operation for event in repository.events(candidate.id)] == [
        "candidate.prepared",
        "candidate.tested",
        "capability.published",
        "capability.disabled",
    ]
