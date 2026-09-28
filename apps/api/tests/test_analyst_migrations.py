import psycopg
import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_security import AnalystScenario
from test_analyst_security import analyst as analyst
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.persistence.analyst_migrations import AnalystMigrationRunner

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_analyst_fixture_down_up_retains_accepted_s2_business_facts(
    analyst_database: str, analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    business = analyst.modeling.service.get(analyst.conversation.business_id)
    runner = AnalystMigrationRunner(analyst_database)
    runner.up()
    assert runner.is_applied()
    runner.down()
    assert not runner.is_applied()
    assert analyst.modeling.service.get(business.id) == business
    runner.up()
    assert runner.is_applied()
    assert analyst.modeling.service.get(business.id) == business


def test_unknown_downstream_reference_blocks_analyst_down_atomically(
    analyst_database: str, analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    runner = AnalystMigrationRunner(analyst_database)
    with psycopg.connect(analyst_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.analyst_test_consumer "
            "(conversation_id uuid REFERENCES platform_business.analyst_conversations(id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert runner.is_applied()
        with secured.access.authenticated("reader-token"):
            assert analyst.app.get(analyst.conversation.id) == analyst.conversation
            assert (
                analyst.app.get_turn(analyst.conversation.id, analyst.turn.id).status
                == "generating"
            )
    finally:
        with psycopg.connect(analyst_database) as connection:
            connection.execute("DROP TABLE platform_business.analyst_test_consumer")
