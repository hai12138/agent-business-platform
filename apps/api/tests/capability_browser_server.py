"""Owned S4 browser fixture: real PG/API/REST worker, synthetic external OIDC only."""

import argparse
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import psycopg
import uvicorn
from access_browser_server import fixture_application
from psycopg import sql
from psycopg.conninfo import make_conninfo
from test_access_postgres import validated_test_dsn

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.capability.composition import build_capability_services
from agent_platform_api.capability.contracts import (
    CapabilityContract,
    ProviderReference,
    ValueSchema,
)
from agent_platform_api.capability.domain import CapabilityKind
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.mapping import FieldMapping, MappingDefinition
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.capability.worker import CapabilityTestWorker
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.configuration import PgBinding, RestBinding
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.integrations.settings import IntegrationSettings
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.capability_test_repository import (
    PostgresCapabilityTestRepository,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService


class QuerySource(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path != "/lookup" or parse_qs(parsed.query) != {"query_id": ["browser-42"]}:
            self.send_error(422)
            return
        body = b'{"raw":"verified-fixture-record"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create-disposable-db", action="store_true", required=True)
    parser.add_argument("--frontend-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18084)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    frontend = args.frontend_dir.resolve()
    if not frontend.is_relative_to(root / ".local" / "s4-browser"):
        parser.error("Dedicated ignored S4 browser build required")
    if not (frontend / "index.html").is_file() or not 1024 <= args.port <= 65535:
        parser.error("Existing build and loopback port required")
    # Create a new owned database; never reset, drop, or truncate shared S1/S3 fixture facts.
    base = validated_test_dsn(os.environ.get("S1_TEST_DATABASE_URL", ""))
    database_name = "s4_browser_" + uuid4().hex
    with psycopg.connect(base, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))
    dsn = make_conninfo(base, dbname=database_name)
    with psycopg.connect(dsn) as connection:
        for migration in sorted(MIGRATION_ROOT.glob("*.up.sql")):
            connection.execute(migration.read_text(encoding="utf-8"))
    os.environ["PLATFORM_DATABASE_URL"] = dsn
    os.environ.pop("PLATFORM_CAPABILITY_RUNTIME", None)
    origin = f"http://127.0.0.1:{args.port}"
    app = fixture_application(dsn, origin, frontend)
    owner = IdentityService(PostgresIdentityRepository(dsn)).resolve_identity(
        issuer=origin + "/synthetic-oidc", subject="reader"
    )
    provider = ThreadingHTTPServer(("127.0.0.1", 0), QuerySource)
    threading.Thread(target=provider.serve_forever, daemon=True).start()
    registry = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    registry.create_source(name="浏览器事件来源", kind="event", actor_id=owner, trace_id=uuid4())
    machine = IdentityService(PostgresIdentityRepository(dsn)).create_service_identity(
        name="Explicit browser callback principal"
    )
    source = registry.create_source(
        name="浏览器真实只读来源", kind="rest", actor_id=owner, trace_id=uuid4()
    )
    binding = RestBinding(
        id=uuid4(),
        revision=1,
        source_id=source.id,
        environment="TEST",
        origin=f"http://127.0.0.1:{provider.server_port}",
        path="/lookup",
        approved_addresses=("127.0.0.1",),
        response_mapping=MappingDefinition(
            fields=(FieldMapping(source=("raw",), target="result"),)
        ),
    )
    registry.bind(binding, actor_id=owner, trace_id=uuid4())
    # Distinct owned external fixture database; no platform/private schema access by this binding.
    external_name = "s4_external_" + uuid4().hex
    username, password = "s4_browser_reader_" + uuid4().hex, uuid4().hex
    with psycopg.connect(base, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(external_name)))
        connection.execute(
            sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(
                sql.Identifier(username), sql.Literal(password)
            )
        )
    with psycopg.connect(make_conninfo(base, dbname=external_name)) as connection:
        connection.execute("CREATE TABLE public.records (id uuid PRIMARY KEY, label text NOT NULL)")
        connection.execute(
            sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(username))
        )
        connection.execute(
            sql.SQL("GRANT SELECT ON public.records TO {}").format(sql.Identifier(username))
        )
    pg_source = registry.create_source(
        name="浏览器真实元数据来源", kind="postgresql", actor_id=owner, trace_id=uuid4()
    )
    pg_credential = uuid4()
    os.environ["S4_BROWSER_METADATA_PASSWORD"] = password
    registry.bind(
        PgBinding(
            id=uuid4(),
            revision=1,
            source_id=pg_source.id,
            environment="TEST",
            host="127.0.0.1",
            port=55432,
            database=external_name,
            username=username,
            credential_ref=pg_credential,
            approved_addresses=("127.0.0.1",),
            schema_name="public",
            table_name="records",
            columns=("id", "label"),
        ),
        actor_id=owner,
        trace_id=uuid4(),
    )
    catalog = CapabilityRegistry(PostgresCapabilityRepository(dsn))
    capability = catalog.detect(
        name="浏览器真实记录查询",
        kind=CapabilityKind.QUERY,
        source_id=source.id,
        actor_id=owner,
        trace_id=uuid4(),
    )
    contract = CapabilityContract(
        kind="Query",
        semantics="Read the explicit isolated browser record",
        side_effect="none",
        risk="low",
        classification="Internal",
        authorization_action="query",
        provider=ProviderReference(source_id=source.id, binding_id=binding.id, revision=1),
        environment="TEST",
        intent="sync",
        timeout_seconds=5,
        input_schema=ValueSchema(
            type="object",
            properties={"query_id": ValueSchema(type="string")},
            required=("query_id",),
        ),
        output_schema=ValueSchema(
            type="object", properties={"result": ValueSchema(type="string")}, required=("result",)
        ),
    )
    catalog.configure(capability.id, 1, contract, actor_id=owner, trace_id=uuid4())
    catalog.review(capability.id, 1, actor_id=owner, trace_id=uuid4())
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    role = roles.create_role(code="s4_browser_operator", name="Explicit S4 TEST reviewer")
    roles.assign_user(role.id, owner)
    access = PostgresAccessRepository(dsn)
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                action,
                resource,
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for resource, action in (
                ("data_source", "read"),
                ("data_source", "create"),
                ("data_source", "discover"),
                ("data_source", "update"),
                ("enterprise_capability", "read"),
                ("enterprise_capability", "create"),
                ("enterprise_capability", "test"),
                ("enterprise_capability", "update"),
            )
        ),
        expected_version=access.policy_snapshot().version,
        actor_id=owner,
    )
    PostgresEgressRepository(dsn).save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(source.id,),
            classifications=("Internal",),
        ),
        expected=None,
        actor_id=owner,
        trace_id=uuid4(),
    )
    integration_settings = IntegrationSettings.model_validate(
        {
            "credentials": [
                {
                    "id": str(pg_credential),
                    "environment": "TEST",
                    "kind": "database_password",
                    "variable": "S4_BROWSER_METADATA_PASSWORD",
                }
            ],
            "network_permits": [
                {
                    "source_id": str(source.id),
                    "environment": "TEST",
                    "host": "127.0.0.1",
                    "port": provider.server_port,
                    "addresses": ["127.0.0.1"],
                },
                {
                    "source_id": str(pg_source.id),
                    "environment": "TEST",
                    "host": "127.0.0.1",
                    "port": 55432,
                    "addresses": ["127.0.0.1"],
                    "database": external_name,
                },
            ],
        }
    )
    services = build_capability_services(dsn, integration_settings)
    app.state.integration_registry = services.sources
    app.state.capability_registry = services.registry
    app.state.capability_testing = services.testing
    app.state.capability_discovery = services.discovery
    app.state.discovery_jobs = services.discovery_jobs
    stopped = threading.Event()
    test_worker = CapabilityTestWorker(services.testing, PostgresCapabilityTestRepository(dsn))

    def work() -> None:
        while not stopped.wait(0.25):
            try:
                test_worker.run_once()
                services.discovery_jobs.run_once()
            except Exception:
                print("S4 browser worker failed; queued facts retained", flush=True)
                return

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    print(
        json.dumps(
            {
                "fixture_database": database_name,
                "capability_id": str(capability.id),
                "service_identity_id": str(machine.id),
                "external_database": external_name,
            }
        ),
        flush=True,
    )
    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    finally:
        stopped.set()
        worker.join(timeout=5)
        provider.shutdown()
        provider.server_close()
    # Retain the uniquely named fixture database for inspection; never automatically delete it.


if __name__ == "__main__":
    main()
