import json
from collections.abc import Iterator
from dataclasses import replace
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4

import pytest
from capability_fixtures import query_contract
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_http_action import action_server as action_server
from test_capability_http_provider import controlled_http_source as controlled_http_source
from test_capability_runtime import capability_runtime_database as capability_runtime_database

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.capability.authorization import (
    CapabilityAuthorization,
    capability_resource_id,
)
from agent_platform_api.capability.contracts import (
    CapabilityReference,
    ProviderReference,
    ResultVerification,
    ValueSchema,
)
from agent_platform_api.capability.domain import CapabilityKind, CapabilityState
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.provider import ProviderResult
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.capability.testing import ContractTesting
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.configuration import RestBinding
from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory, NetworkPermit
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.capability_test_migrations import CapabilityTestMigrationRunner
from agent_platform_api.persistence.capability_test_repository import (
    PostgresCapabilityTestRepository,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def contract_test_database(capability_runtime_database: str) -> Iterator[str]:  # noqa: F811
    runner = CapabilityTestMigrationRunner(capability_runtime_database)
    runner.up()
    try:
        yield capability_runtime_database
    finally:
        runner.down()


@pytest.mark.parametrize(
    "scenario",
    [
        "passed",
        "invalid_output",
        "revoked",
        "changed_contract",
        "publish_denied",
        "interrupted",
        "concurrent",
        "rollback",
        "policy_disabled",
        "action_passed",
        "action_unknown",
        "event_passed",
        "event_invalid_signature",
        "event_expired",
        "event_wrong_run",
        "event_runtime_envelope",
        "event_predicate_unsatisfied",
        "event_revoked",
        "event_disabled_source_identity",
    ],
)
def test_governed_candidate_test_uses_real_provider_and_durable_evidence_before_publish(
    contract_test_database: str,
    controlled_http_source: str,  # noqa: F811
    scenario: str,
    action_server: str,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    valid_output = scenario != "invalid_output"
    is_action = scenario.startswith("action_")
    is_event = scenario.startswith("event_")
    credential = uuid4()
    monkeypatch.setenv("S4_TEST_CATALOG_TOKEN", "synthetic-provider-only")
    dsn = contract_test_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    issuer = "https://governance.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    identities.bind_identity(platform_user_id=owner.id, issuer=issuer, subject="owner")
    access = PostgresAccessRepository(dsn)
    access.bootstrap(owner.id, trusted_issuer=issuer)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    reviewer = roles.create_role(code="capability-reviewer", name="Capability reviewer")
    roles.assign_user(reviewer.id, owner.id)
    integrations = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    source = integrations.create_source(
        name="Controlled source",
        kind="event" if is_event else "rest",
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    from agent_platform_api.integrations.configuration import CallbackBinding

    binding: RestBinding | CallbackBinding = RestBinding(
        id=uuid4(),
        revision=1,
        source_id=source.id,
        environment="TEST",
        origin=action_server if is_action else controlled_http_source,
        path=("/uncertain" if scenario == "action_unknown" else "/apply")
        if is_action
        else "/inventory",
        method="POST" if is_action else "GET",
        authentication="bearer" if is_action else "none",
        credential_ref=credential if is_action else None,
        approved_addresses=("127.0.0.1",),
    )
    if is_event:
        machine = identities.create_service_identity(name="Event source")
        binding = CallbackBinding(
            id=uuid4(),
            source_id=source.id,
            revision=1,
            environment="TEST",
            service_identity_id=machine.id,
            signing_credential_ref=credential,
        )
    integrations.bind(binding, actor_id=owner.id, trace_id=uuid4())
    registry = CapabilityRegistry(PostgresCapabilityRepository(dsn))
    candidate = registry.detect(
        name="Inventory query",
        kind=CapabilityKind.EVENT
        if is_event
        else (CapabilityKind.ACTION if is_action else CapabilityKind.QUERY),
        source_id=source.id,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    reference = CapabilityReference(capability_id=candidate.id, version=1)
    contract = query_contract(source.id).model_copy(
        update={
            "output_schema": ValueSchema(
                type="object",
                properties={"available": ValueSchema(type="integer" if valid_output else "string")},
                required=("available",),
            ),
            "provider": ProviderReference(
                source_id=source.id,
                binding_id=binding.id,
                revision=1,
            ),
        }
    )
    if is_action:
        contract = contract.model_copy(
            update={
                "kind": "Action",
                "side_effect": "external_write",
                "authorization_action": "action",
                "idempotency": "provider_key",
                "verification": ResultVerification(field_path=("verified",), expected=True),
                "output_schema": ValueSchema(
                    type="object",
                    properties={"verified": ValueSchema(type="boolean")},
                    required=("verified",),
                ),
            }
        )
    if is_event:
        from agent_platform_api.capability.contracts import EventContract

        contract = contract.model_copy(
            update={
                "kind": "Event",
                "side_effect": "external_event",
                "intent": "async",
                "authorization_action": "subscribe",
                "event": EventContract(name="inventory.updated"),
            }
        )
        if scenario == "event_predicate_unsatisfied":
            contract = contract.model_copy(
                update={"verification": ResultVerification(field_path=("available",), expected=8)}
            )
    registry.configure(candidate.id, 1, contract, actor_id=owner.id, trace_id=uuid4())
    registry.review(candidate.id, 1, actor_id=owner.id, trace_id=uuid4())
    grants = tuple(
        PermissionPolicy(
            uuid4(),
            reviewer.id,
            PermissionDomain.PLATFORM,
            action,
            "enterprise_capability",
            DecisionEffect.ALLOW,
            DataScope.EXPLICIT_RESOURCES,
            "TEST",
            (capability_resource_id(reference),),
        )
        for action in ("test", "publish")
    )
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        reviewer.id,
        grants,
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    egress = PostgresEgressRepository(dsn)
    egress.save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(source.id,),
            classifications=("Internal",),
        ),
        expected=None,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    service = ContractTesting(
        PostgresCapabilityTestRepository(dsn),
        registry,
        CapabilityAuthorization(
            access,
            PostgresPrincipalDirectory(dsn),
            AuthorizationService(CasbinAuthorizationEngine()),
            egress,
        ),
        GovernedProviderFactory(
            integrations,
            EnvironmentCredentialResolver(
                {
                    (credential, "TEST"): (
                        "callback_secret" if is_event else "bearer",
                        "S4_TEST_CATALOG_TOKEN",
                    )
                }
            ),
            permits=(
                NetworkPermit(
                    source.id,
                    "TEST",
                    "127.0.0.1",
                    urlsplit(binding.origin).port or 80 if isinstance(binding, RestBinding) else 80,
                    ("127.0.0.1",),
                ),
            ),
            protected_databases=("s1_identity_test",),
        ),
    )
    actor = Subject(owner.id, SubjectKind.HUMAN)
    request_id = uuid4()
    queued = service.prepare(
        reference, inputs={}, actor=actor, request_id=request_id, trace_id=uuid4()
    )
    assert queued.state == "queued"
    assert (
        service.prepare(
            reference, inputs={}, actor=actor, request_id=request_id, trace_id=uuid4()
        ).id
        == queued.id
    )
    repository = PostgresCapabilityTestRepository(dsn)
    if scenario in ("revoked", "policy_disabled"):
        if scenario == "revoked":
            access.replace_role_policies(
                PermissionDomain.PLATFORM,
                reviewer.id,
                (),
                expected_version=access.policy_snapshot().version,
                actor_id=owner.id,
            )
        else:
            policy = egress.policies()[0]
            egress.save(
                policy.model_copy(update={"revision": 2, "enabled": False}),
                expected=1,
                actor_id=owner.id,
                trace_id=uuid4(),
            )
        assert service.dispatch(queued.id).state == "rejected"
        assert registry.get(candidate.id).state is CapabilityState.REVIEW
        return
    if scenario == "interrupted":
        claimed = repository.save(
            queued.model_copy(update={"revision": 2, "state": "dispatching"}), 1
        )
        held = service.recover(claimed.id, actor=actor, expected_revision=2, trace_id=uuid4())
        assert held.state == "result_unknown"
        assert service.dispatch(claimed.id) == held
        late = service.observe(
            claimed.id,
            expected_revision=claimed.revision,
            result=ProviderResult(
                outcome="response", code="late_response", output={"available": 7}
            ),
        )
        assert late == held
        late_observation = repository.events(held.id)[-1].observation
        assert late_observation is not None
        assert late_observation.output == {"available": 7}
        tested = service.attach(held.id, actor=actor, trace_id=uuid4())
        assert tested.test_evidence is not None and not tested.test_evidence.passed
        return
    if is_event:
        import hashlib
        import hmac

        specimen = {
            "purpose": "contract_test",
            "test_run_id": str(queued.id),
            "event_id": str(uuid4()),
            "capability": reference.model_dump(mode="json"),
            "provider": contract.provider.model_dump(mode="json"),
            "environment": "TEST",
            "name": "inventory.updated",
            "output": {"available": 7},
        }
        if scenario == "event_wrong_run":
            specimen["test_run_id"] = str(uuid4())
        if scenario == "event_runtime_envelope":
            specimen.pop("purpose")
            specimen["invocation_id"] = specimen.pop("test_run_id")
        body = json.dumps(specimen).encode()
        signature = hmac.new(
            b"synthetic-provider-only", b"1800000000." + body, hashlib.sha256
        ).hexdigest()
        if scenario == "event_invalid_signature":
            signature = "0" * 64
        if scenario in ("event_revoked", "event_disabled_source_identity"):
            if scenario == "event_revoked":
                access.replace_role_policies(
                    PermissionDomain.PLATFORM,
                    reviewer.id,
                    (),
                    expected_version=access.policy_snapshot().version,
                    actor_id=owner.id,
                )
            else:
                from agent_platform_api.identity.domain import LifecycleStatus

                assert isinstance(binding, CallbackBinding)
                identities.set_service_identity_status(
                    binding.service_identity_id, LifecycleStatus.DISABLED
                )
            with pytest.raises(AccessDeniedError):
                service.test_event(
                    queued.id,
                    actor=actor,
                    body=body,
                    timestamp="1800000000",
                    signature=signature,
                    now_epoch=1800000000,
                    trace_id=uuid4(),
                )
            assert repository.get(queued.id).state == "queued"
            assert registry.get(candidate.id).state is CapabilityState.REVIEW
            if scenario == "event_revoked":
                assert not access.list_audits()[-1].allowed
            return
        completed = service.test_event(
            queued.id,
            actor=actor,
            body=body,
            timestamp="1800000000",
            signature=signature,
            now_epoch=1800000301 if scenario == "event_expired" else 1800000000,
            trace_id=uuid4(),
        )
        assert completed.observation is not None
        if scenario != "event_passed":
            assert completed.state == "failed" and completed.output == {}
            tested = service.attach(queued.id, actor=actor, trace_id=uuid4())
            assert tested.test_evidence is not None and not tested.test_evidence.passed
            with pytest.raises(CapabilityConflict):
                service.publish(reference, actor=actor, trace_id=uuid4())
            return
        assert completed.observation.external_reference == hashlib.sha256(body).hexdigest()
    elif scenario == "concurrent":
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=2) as workers:
            tuple(workers.map(service.dispatch, (queued.id, queued.id)))
        completed = repository.get(queued.id)
        assert [event.state for event in repository.events(queued.id)] == [
            "queued",
            "dispatching",
            "passed",
        ]
    else:
        completed = service.dispatch(queued.id)
    if not valid_output or scenario == "action_unknown":
        assert completed.state == ("result_unknown" if is_action else "failed")
        assert service.dispatch(queued.id) == completed
        if is_action:
            with urlopen(action_server + "/state", timeout=2) as response:
                assert json.load(response) == {"effects": 1}
        tested = service.attach(queued.id, actor=actor, trace_id=uuid4())
        assert tested.test_evidence is not None and not tested.test_evidence.passed
        with pytest.raises(CapabilityConflict):
            service.publish(reference, actor=actor, trace_id=uuid4())
        assert registry.get(candidate.id).state is CapabilityState.TEST
        return
    assert completed.state == "passed"
    assert completed.output == ({"verified": True} if is_action else {"available": 7})
    if is_action:
        with urlopen(action_server + "/state", timeout=2) as response:
            assert json.load(response) == {"effects": 1}
    assert service.dispatch(queued.id) == completed
    if scenario == "changed_contract":
        registry.configure(
            candidate.id,
            1,
            contract.model_copy(update={"semantics": "Changed contract"}),
            actor_id=owner.id,
            trace_id=uuid4(),
        )
        registry.review(candidate.id, 1, actor_id=owner.id, trace_id=uuid4())
        with pytest.raises(CapabilityConflict, match="test_contract_changed"):
            service.attach(queued.id, actor=actor, trace_id=uuid4())
        assert registry.get(candidate.id).test_evidence is None
        assert repository.get(queued.id) == completed
        return
    tested = service.attach(queued.id, actor=actor, trace_id=uuid4())
    assert tested.state is CapabilityState.TEST and tested.test_evidence is not None
    assert tested.test_evidence.passed
    assert tested.test_evidence.evidence_ref == "capability-test:" + str(completed.id)
    if scenario == "publish_denied":
        access.replace_role_policies(
            PermissionDomain.PLATFORM,
            reviewer.id,
            (replace(grants[0], id=uuid4()),),
            expected_version=access.policy_snapshot().version,
            actor_id=owner.id,
        )
        with pytest.raises(AccessDeniedError):
            service.publish(reference, actor=actor, trace_id=uuid4())
        assert registry.get(candidate.id) == tested
        return
    published = service.publish(reference, actor=actor, trace_id=uuid4())
    assert published.state is CapabilityState.PUBLISHED
    assert (
        registry.resolve(reference.capability_id, reference.version, for_binding=True) == published
    )
    assert PostgresCapabilityTestRepository(dsn).get(queued.id) == completed
    if scenario == "passed":
        from agent_platform_api.events.delivery import EventDispatcher
        from agent_platform_api.events.journal import EventJournalConsumer
        from agent_platform_api.persistence.delivery_migrations import DeliveryMigrationRunner
        from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
        from agent_platform_api.persistence.journal_migrations import JournalMigrationRunner
        from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

        delivery_migration, journal_migration = (
            DeliveryMigrationRunner(dsn),
            JournalMigrationRunner(dsn),
        )
        delivery_migration.up()
        journal_migration.up()
        try:
            journal = PostgresEventJournalRepository(dsn)
            dispatcher = EventDispatcher(
                PostgresDeliveryRepository(dsn), (EventJournalConsumer(journal),)
            )
            subscription = dispatcher.register(
                consumer="platform-event-journal",
                version=1,
                stream="capability_tests",
                actor_id=owner.id,
                trace_id=uuid4(),
                start_policy="replay_existing",
            )
            assert dispatcher.scan(subscription.id) == 3
            for _ in range(3):
                assert dispatcher.dispatch_one(subscription.id) is not None
            assert [event.payload["state"] for event in journal.events()] == [
                "queued",
                "dispatching",
                "passed",
            ]
        finally:
            journal_migration.down()
            delivery_migration.down()
    if scenario == "rollback":
        import psycopg

        before = repository.events(queued.id)
        with psycopg.connect(dsn) as connection:
            connection.execute("""CREATE TABLE public.s4_contract_test_reference (
                run_id uuid REFERENCES platform_capability_test.runs(id))""")
            connection.execute(
                "INSERT INTO public.s4_contract_test_reference VALUES (%s)", (queued.id,)
            )
        try:
            with pytest.raises(psycopg.errors.DependentObjectsStillExist):
                CapabilityTestMigrationRunner(dsn).down()
            CapabilityTestMigrationRunner(dsn).up()
            assert repository.get(queued.id) == completed
            assert repository.events(queued.id) == before
        finally:
            with psycopg.connect(dsn) as connection:
                connection.execute("DROP TABLE public.s4_contract_test_reference")
