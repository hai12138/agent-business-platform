"""Entry configuration integrity via public repositories and isolated migration probes."""

from datetime import UTC, datetime
from typing import LiteralString
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import AssemblyIntegrityScenario
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.entry_domain import (
    AgentEntryPolicy,
    AgentRuntimeConfiguration,
    BusinessRoleEntrySelector,
    HumanEntrySelector,
    SubjectEntrySelector,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.business.domain import SubjectOrgUnit, SubjectPerson
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.agent_entry_migrations import AgentEntryMigrationRunner
from agent_platform_api.persistence.agent_entry_repository import PostgresAgentEntryRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def signed(configuration: AgentRuntimeConfiguration) -> AgentRuntimeConfiguration:
    return configuration.model_copy(
        update={
            "digest": snapshot_hash(configuration.model_dump(mode="json", exclude={"digest"})),
        }
    )


def configuration_for(
    scenario: AssemblyIntegrityScenario, policy: AgentEntryPolicy | None = None
) -> AgentRuntimeConfiguration:
    owner = scenario.source.subject.id
    return signed(
        AgentRuntimeConfiguration(
            id=uuid4(),
            agent_id=scenario.draft.id,
            agent_version_id=scenario.frozen.id,
            agent_hash=scenario.frozen.integrity_hash,
            revision=1,
            policy=policy
            or AgentEntryPolicy(
                access=HumanEntrySelector(user_ids=(owner,)),
                test_audience_user_ids=(owner,),
                channels=("web",),
            ),
            digest="0" * 64,
            actor_id=owner,
            trace_id=uuid4(),
            configured_at=datetime.now(UTC),
        )
    )


@pytest.mark.parametrize("tamper", ["agent", "version", "hash", "digest", "foreign_version"])
def test_runtime_repository_rejects_forged_version_source_or_digest_atomically(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario, tamper: str
) -> None:
    scenario = assembled_agent
    repository = PostgresAgentEntryRepository(entry_database)
    original = configuration_for(scenario)
    if tamper == "foreign_version":
        foreign = scenario.service.create(
            scenario.draft.configuration,
            subject=scenario.source.subject,
            trace_id=uuid4(),
        )
        version = scenario.service.freeze(
            foreign.id, foreign.revision, subject=scenario.source.subject, trace_id=uuid4()
        )
        proposed = original.model_copy(
            update={"agent_version_id": version.id, "agent_hash": version.integrity_hash}
        )
    else:
        field = {"agent": "agent_id", "version": "agent_version_id", "hash": "agent_hash"}
        proposed = (
            original.model_copy(update={field[tamper]: "0" * 64 if tamper == "hash" else uuid4()})
            if tamper != "digest"
            else original
        )
    proposed = signed(proposed)
    if tamper == "digest":
        proposed = proposed.model_copy(update={"digest": "0" * 64})
        with pytest.raises(AgentError, match="agent_runtime_integrity_conflict"):
            repository.save(proposed, 0)
    else:
        with pytest.raises(psycopg.IntegrityError):
            repository.save(proposed, 0)
    assert repository.find(original.agent_version_id) is None
    assert repository.find(proposed.agent_version_id) is None
    with pytest.raises(AgentError, match="agent_runtime_not_found"):
        repository.get(original.id)
    assert (
        scenario.service.repository.version(scenario.draft.id, scenario.frozen.id)
        == scenario.frozen
    )
    repository.save(original, 0)
    assert repository.get(original.id) == original
    assert repository.history(original.id) == (original,)
    assert len(repository.events(original.id)) == 1


@pytest.mark.parametrize("selector", ["platform_role", "missing_role", "missing_user", "audience"])
def test_runtime_selector_foreign_keys_require_humans_and_business_role_catalog(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario, selector: str
) -> None:
    scenario = assembled_agent
    original = configuration_for(scenario)
    if selector in ("platform_role", "missing_role"):
        role_id = uuid4()
        if selector == "platform_role":
            role_id = (
                PlatformRoleService(PostgresPlatformRoleRepository(entry_database))
                .create_role(code="entry-integrity-platform-only", name="Not a Business Role")
                .id
            )
        policy = original.policy.model_copy(
            update={"access": BusinessRoleEntrySelector(role_ids=(role_id,))}
        )
    elif selector == "missing_user":
        policy = original.policy.model_copy(
            update={"access": HumanEntrySelector(user_ids=(uuid4(),))}
        )
    else:
        policy = original.policy.model_copy(update={"test_audience_user_ids": (uuid4(),)})
    repository = PostgresAgentEntryRepository(entry_database)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        repository.save(signed(original.model_copy(update={"policy": policy})), 0)
    assert repository.find(original.agent_version_id) is None
    valid = signed(
        original.model_copy(
            update={
                "policy": original.policy.model_copy(
                    update={
                        "access": BusinessRoleEntrySelector(role_ids=(scenario.source.role_id,))
                    }
                )
            }
        )
    )
    repository.save(valid, 0)
    assert repository.get(valid.id) == valid
    assert repository.history(valid.id) == (valid,)
    assert len(repository.events(valid.id)) == 1


@pytest.mark.parametrize("existing", [False, True])
def test_runtime_configuration_outbox_failure_rolls_back_head_history_and_selectors(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario, existing: bool
) -> None:
    repository = PostgresAgentEntryRepository(entry_database)
    original = configuration_for(assembled_agent)
    if existing:
        repository.save(original, 0)
    events = repository.events(original.id) if existing else ()
    proposed = signed(
        original.model_copy(
            update={
                "revision": 2 if existing else 1,
                "trace_id": uuid4(),
                "policy": original.policy.model_copy(
                    update={
                        "access": BusinessRoleEntrySelector(
                            role_ids=(assembled_agent.source.role_id,)
                        ),
                        "test_audience_user_ids": (assembled_agent.source.other.id,),
                    }
                ),
            }
        )
    )
    with psycopg.connect(entry_database) as connection:
        connection.execute(
            "ALTER TABLE platform_agent.runtime_configuration_outbox "
            "ADD CONSTRAINT fixture_reject_entry_event CHECK (false) NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            repository.save(proposed, 1 if existing else 0)
        if existing:
            assert repository.get(original.id) == original
            assert repository.history(original.id) == (original,)
            assert repository.events(original.id) == events
        else:
            assert repository.find(original.agent_version_id) is None
            with pytest.raises(AgentError, match="agent_runtime_not_found"):
                repository.get(original.id)
    finally:
        with psycopg.connect(entry_database) as connection:
            connection.execute(
                "ALTER TABLE platform_agent.runtime_configuration_outbox "
                "DROP CONSTRAINT fixture_reject_entry_event"
            )
    # Retrying the same revision also proves failed selector inserts left no conflicting rows.
    repository.save(proposed, 1 if existing else 0)
    assert repository.find(original.agent_version_id) == proposed
    assert repository.history(original.id) == ((original, proposed) if existing else (proposed,))
    assert len(repository.events(original.id)) == len(events) + 1
    assert repository.events(original.id)[-1].trace_id == proposed.trace_id


def test_runtime_revision_selector_and_event_history_cannot_be_rewritten_or_removed(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario
) -> None:
    repository = PostgresAgentEntryRepository(entry_database)
    first = configuration_for(assembled_agent)
    repository.save(first, 0)
    second = signed(
        first.model_copy(
            update={
                "revision": 2,
                "trace_id": uuid4(),
                "policy": first.policy.model_copy(
                    update={
                        "access": BusinessRoleEntrySelector(
                            role_ids=(assembled_agent.source.role_id,)
                        )
                    }
                ),
            }
        )
    )
    repository.save(second, 1)
    original_events = repository.events(first.id)
    statements: tuple[LiteralString, ...] = (
        "UPDATE platform_agent.runtime_configuration_revisions SET digest=digest "
        "WHERE configuration_id=%s AND revision=1",
        "DELETE FROM platform_agent.runtime_configuration_revisions WHERE configuration_id=%s",
        "UPDATE platform_agent.runtime_entry_subjects SET position=position "
        "WHERE configuration_id=%s AND revision=1",
        "DELETE FROM platform_agent.runtime_entry_subjects WHERE configuration_id=%s",
        "UPDATE platform_agent.runtime_configuration_outbox SET actor_id=actor_id "
        "WHERE configuration_id=%s",
        "DELETE FROM platform_agent.runtime_configuration_outbox WHERE configuration_id=%s",
        "DELETE FROM platform_agent.runtime_configurations WHERE id=%s",
    )
    for statement in statements:
        with pytest.raises(psycopg.DatabaseError), psycopg.connect(entry_database) as connection:
            connection.execute(statement, (first.id,))
        assert repository.get(first.id) == second
        assert repository.history(first.id) == (first, second)
        assert repository.events(first.id) == original_events
    with pytest.raises(psycopg.DatabaseError), psycopg.connect(entry_database) as connection:
        connection.execute(
            "TRUNCATE platform_agent.runtime_configuration_outbox, "
            "platform_agent.runtime_entry_subjects, "
            "platform_agent.runtime_configuration_revisions, platform_agent.runtime_configurations"
        )
    assert repository.get(first.id) == second
    assert repository.history(first.id) == (first, second)
    assert repository.events(first.id) == original_events


@pytest.mark.parametrize("kind", ["users", "business_roles"])
@pytest.mark.parametrize("omit", ["access", "audience"])
def test_migration_requires_all_selector_references_before_committing_a_revision(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario, kind: str, omit: str
) -> None:
    scenario = assembled_agent
    users = (scenario.source.subject.id, scenario.source.other.id)
    policy = AgentEntryPolicy(
        access=HumanEntrySelector(user_ids=users)
        if kind == "users"
        else BusinessRoleEntrySelector(role_ids=(scenario.source.role_id,)),
        test_audience_user_ids=users,
        channels=("web",),
    )
    config = configuration_for(scenario, policy)
    # Schema probe deliberately omits a declared reference. No repository internals are called.
    rows: list[tuple[str, int, UUID | None, UUID | None]] = (
        [("access_user", index, user_id, None) for index, user_id in enumerate(users)]
        if kind == "users"
        else [("access_role", 0, None, scenario.source.role_id)]
    )
    rows += [("audience_user", index, user_id, None) for index, user_id in enumerate(users)]
    omitted = rows[1 if kind == "users" else 0] if omit == "access" else rows[-1]
    with (
        pytest.raises(psycopg.errors.CheckViolation),
        psycopg.connect(entry_database) as connection,
    ):
        connection.execute(
            "INSERT INTO platform_agent.runtime_configurations "
            "(id,agent_id,agent_version_id,agent_hash,revision,digest,payload) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (
                config.id,
                config.agent_id,
                config.agent_version_id,
                config.agent_hash,
                config.revision,
                config.digest,
                Jsonb(config.model_dump(mode="json")),
            ),
        )
        connection.execute(
            "INSERT INTO platform_agent.runtime_configuration_revisions "
            "(configuration_id,revision,digest,actor_id,payload) VALUES (%s,%s,%s,%s,%s)",
            (
                config.id,
                config.revision,
                config.digest,
                config.actor_id,
                Jsonb(config.model_dump(mode="json")),
            ),
        )
        for selector, position, user_id, role_id in rows:
            if (selector, position, user_id, role_id) != omitted:
                connection.execute(
                    "INSERT INTO platform_agent.runtime_entry_subjects "
                    "(configuration_id,revision,selector,position,user_id,role_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s)",
                    (config.id, config.revision, selector, position, user_id, role_id),
                )
    repository = PostgresAgentEntryRepository(entry_database)
    assert repository.find(config.agent_version_id) is None
    repository.save(config, 0)
    assert repository.history(config.id) == (config,)


def test_entry_migration_up_down_up_preserves_agent_and_publication_source_facts(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario
) -> None:
    scenario = assembled_agent
    runner = AgentEntryMigrationRunner(entry_database)
    repository = PostgresAgentEntryRepository(entry_database)
    config = configuration_for(scenario)
    repository.save(config, 0)
    history = scenario.service.repository.history(scenario.draft.id)
    events = scenario.service.repository.events(scenario.draft.id)
    runner.up()
    runner.up()
    assert repository.get(config.id) == config
    runner.down()
    assert not runner.is_applied()
    assert (
        scenario.service.repository.version(scenario.draft.id, scenario.frozen.id)
        == scenario.frozen
    )
    assert scenario.service.repository.history(scenario.draft.id) == history
    assert scenario.service.repository.events(scenario.draft.id) == events
    assert (
        scenario.source.services.publications.repository.publication(scenario.publication.id)
        == scenario.publication
    )
    assert (
        scenario.source.services.publications.modeling.version(
            scenario.source.version.business_id, scenario.source.version.id
        )
        == scenario.source.version
    )
    runner.up()
    assert runner.is_applied()
    assert repository.find(config.agent_version_id) is None
    repository.save(config, 0)
    assert repository.get(config.id) == config


def test_entry_migration_down_refuses_unknown_downstream_reference_atomically(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario
) -> None:
    scenario = assembled_agent
    repository = PostgresAgentEntryRepository(entry_database)
    config = configuration_for(scenario)
    repository.save(config, 0)
    events = repository.events(config.id)
    with psycopg.connect(entry_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.entry_rollback_probe "
            "(configuration_id uuid REFERENCES platform_agent.runtime_configurations(id))"
        )
        connection.execute(
            "INSERT INTO platform_business.entry_rollback_probe (configuration_id) VALUES (%s)",
            (config.id,),
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            AgentEntryMigrationRunner(entry_database).down()
        assert AgentEntryMigrationRunner(entry_database).is_applied()
        assert repository.get(config.id) == config
        assert repository.history(config.id) == (config,)
        assert repository.events(config.id) == events
        assert (
            scenario.service.repository.version(scenario.draft.id, scenario.frozen.id)
            == scenario.frozen
        )
    finally:
        with psycopg.connect(entry_database) as connection:
            connection.execute("DROP TABLE platform_business.entry_rollback_probe")


def test_a_configuration_selected_by_people_and_departments_is_stored_and_read_back(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario
) -> None:
    """0032 only knew users and business roles; saving this was refused at commit."""
    scenario = assembled_agent
    original = configuration_for(scenario)
    policy = original.policy.model_copy(
        update={
            "access": SubjectEntrySelector(
                subjects=(
                    SubjectPerson(kind="person", user_ids=(scenario.source.subject.id,)),
                    SubjectOrgUnit(kind="org_unit", unit_ids=(uuid4(),), include_descendants=True),
                )
            )
        }
    )
    saved = signed(original.model_copy(update={"policy": policy}))
    repository = PostgresAgentEntryRepository(entry_database)
    repository.save(saved, 0)
    assert repository.get(saved.id) == saved
    assert repository.get(saved.id).policy.access.kind == "subjects"
    assert repository.history(saved.id) == (saved,)
    with psycopg.connect(entry_database) as connection:
        stored = connection.execute(
            "SELECT count(*) FROM platform_agent.runtime_entry_subjects"
            " WHERE configuration_id = %s AND selector IN ('access_user', 'access_role')",
            (saved.id,),
        ).fetchone()
    assert stored == (0,)
