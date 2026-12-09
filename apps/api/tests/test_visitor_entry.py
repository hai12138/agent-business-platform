"""The dedicated visitor entry path: public entry, eligible version, system visitor user only."""

from __future__ import annotations

from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database  # noqa: F401
from test_agent_assembly import agent_database as agent_database  # noqa: F401
from test_agent_assembly_integrity import assembled_agent as assembled_agent  # noqa: F401
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority  # noqa: F401
from test_agent_entry_configuration import entry_database as entry_database  # noqa: F401
from test_business_postgres import modeling_database as modeling_database  # noqa: F401
from test_business_publication import publication_database as publication_database  # noqa: F401
from test_runtime_postgres import runtime_database as runtime_database  # noqa: F401

from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.visitor.repository import PostgresVisitorRepository
from agent_platform_api.visitor.scope import VisitorGrant, visitor_scope

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]
UP = (MIGRATION_ROOT / "0150_visitor_access.up.sql").read_text(encoding="utf-8")
STUB = (
    "CREATE SCHEMA IF NOT EXISTS platform_content;"
    " CREATE TABLE IF NOT EXISTS platform_content.asset (id uuid PRIMARY KEY);"
)


def test_visitor_path_needs_public_entry_eligible_version_and_the_system_user(
    entry_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    person = scenario.assembly.source.other
    with psycopg.connect(entry_database, autocommit=True) as connection:
        connection.execute(STUB)
        connection.execute(UP)
    try:
        agent_id = scenario.assembly.draft.id
        tenant = scenario.administration.authority.directory.agent_tenant(agent_id) or uuid4()
        system = PostgresVisitorRepository(entry_database).system_user(tenant)
        visitor = Subject(id=system, kind=SubjectKind.HUMAN)
        with pytest.raises(AgentError, match="agent_public_unavailable"):
            scenario.configure(
                AgentEntryPolicy(
                    access=HumanEntrySelector(user_ids=(person.id,)),
                    test_audience_user_ids=(person.id,),
                    channels=("web",),
                    public_visitor=True,
                )
            )
        scenario.administration.visitor_policy = lambda version: "agent_public_business"
        with pytest.raises(AgentError, match="agent_public_business"):
            scenario.configure(
                AgentEntryPolicy(
                    access=HumanEntrySelector(user_ids=(person.id,)),
                    test_audience_user_ids=(person.id,),
                    channels=("web",),
                    public_visitor=True,
                )
            )
        scenario.administration.visitor_policy = lambda version: None
        public = scenario.configure(
            AgentEntryPolicy(
                access=HumanEntrySelector(user_ids=(person.id,)),
                test_audience_user_ids=(person.id,),
                channels=("web", "h5"),
                public_visitor=True,
            )
        )
        entry = scenario.entry
        grant = VisitorGrant(tenant, system, uuid4())
        calls: list[UUID] = []

        def policy(version: object) -> str | None:
            calls.append(tenant)
            return None

        def open_entry(subject: Subject = visitor, channel: str = "h5") -> object:
            return entry._context(public, channel, subject, "runtime", uuid4())  # noqa: SLF001

        # no grant: the system user is not in any audience, so the normal path refuses it
        with pytest.raises(AccessDeniedError):
            open_entry()
        with visitor_scope(grant):
            with pytest.raises(AccessDeniedError):  # no visitor policy installed
                open_entry()
            entry.visitor_policy = policy
            context = open_entry()
            assert context.subject == visitor and context.mode == "runtime"  # type: ignore[attr-defined]
            agent_tenant = scenario.administration.authority.directory.agent_tenant(agent_id)
            if agent_tenant is not None:
                with visitor_scope(VisitorGrant(uuid4(), system, grant.link)):
                    with pytest.raises(AccessDeniedError):  # another tenant's link
                        open_entry()
            with pytest.raises(AccessDeniedError):  # wechat is never a visitor channel
                open_entry(channel="wechat")
            entry.visitor_policy = lambda version: "agent_public_business"
            with pytest.raises(AccessDeniedError):  # eligibility is re-checked on every open
                open_entry()
            entry.visitor_policy = policy
            # a person is never given the visitor path: the grant only fits the system user
            with pytest.raises(AccessDeniedError):
                open_entry(Subject(id=uuid4(), kind=SubjectKind.HUMAN))
        # the same entry without public_visitor is refused for visitors
        private = scenario.administration.configure(
            scenario.assembly.draft.id,
            scenario.assembly.frozen.id,
            public.revision,
            AgentEntryPolicy(
                access=HumanEntrySelector(user_ids=(person.id,)),
                test_audience_user_ids=(person.id,),
                channels=("web", "h5"),
            ),
            subject=scenario.assembly.source.subject,
            trace_id=uuid4(),
        )
        with visitor_scope(grant), pytest.raises(AccessDeniedError):
            entry._context(private, "h5", visitor, "runtime", uuid4())  # noqa: SLF001
    finally:
        with psycopg.connect(entry_database, autocommit=True) as connection:
            connection.execute("DROP SCHEMA IF EXISTS platform_visitor CASCADE")
            connection.execute("DROP SCHEMA IF EXISTS platform_content CASCADE")
