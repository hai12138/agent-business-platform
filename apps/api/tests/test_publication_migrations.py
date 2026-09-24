from uuid import uuid4

import psycopg
import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.publication_migrations import PublicationMigrationRunner
from agent_platform_api.persistence.publication_repository import PostgresPublicationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_publication_up_down_up_preserves_prior_facts(publication_database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(publication_database))
    user = identities.create_platform_user()
    modeling = ModelingService(PostgresBusinessRepository(publication_database))
    business = modeling.create(structurally_ready_blueprint(), actor_id=user.id, trace_id=uuid4())
    version = modeling.freeze(business.id, 1, actor_id=user.id, trace_id=uuid4())
    runner = PublicationMigrationRunner(publication_database)
    assert runner.is_applied()
    runner.up()
    runner.down()
    assert not runner.is_applied()
    assert modeling.version(business.id, version.id) == version
    assert PostgresIdentityRepository(publication_database).get_platform_user(user.id) == user
    runner.up()
    runner.up()
    assert runner.is_applied()
    assert PostgresPublicationRepository(publication_database).publications() == ()


def test_publication_down_refuses_downstream_reference_atomically(
    publication_database: str,
) -> None:
    runner = PublicationMigrationRunner(publication_database)
    with psycopg.connect(publication_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.publication_rollback_probe "
            "(publication_id uuid REFERENCES platform_publication.publications(id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert runner.is_applied()
        assert PostgresPublicationRepository(publication_database).publications() == ()
    finally:
        with psycopg.connect(publication_database) as connection:
            connection.execute("DROP TABLE platform_business.publication_rollback_probe")
