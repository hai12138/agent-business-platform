"""Actual application/repositories, fresh owned PG, synthetic external identity only."""
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any
from uuid import uuid4

import test_model_configuration_postgres as setup
from test_access_http import access_request, bearer
from tools.analyst_owned_postgres import owned_postgres

from agent_platform_api.authorization.domain import DataScope
from agent_platform_api.main import create_app


@dataclass
class CatalogPg:
    target: Any
    dsn: str
    secured: Any
    app: Any
    role: Any
    rules: tuple[Any, ...]

    def grant(self, rules):
        self.secured.store.replace_role_policies(
            setup.PermissionDomain.PLATFORM, self.role.id,
            tuple(replace(p, id=uuid4()) for p in rules),
            expected_version=self.secured.store.policy_snapshot().version,
            actor_id=self.secured.admin_id,
        )

    def request(self, method, path, body=None):
        return access_request(self.app, method, path, body, bearer("reader-token"))

    def model(self, *, name="Catalog model", environment="TEST"):
        return self.app.state.model_governance.save(
            setup.ModelConfiguration(name=name, provider="Synthetic", model_id="metadata-only",
                endpoint="https://catalog.example.invalid", type="Chat", location="cloud",
                environment=environment), "Owned integration metadata", self.actor, uuid4(),
        )

    @property
    def actor(self):
        return setup.Subject(self.secured.reader_id, setup.SubjectKind.HUMAN)

    def policy(self, *, scope="platform", business_id=None, **extra):
        policy = setup.EgressPolicy(id=uuid4(), revision=1, scope=scope, business_id=business_id,
            environment="TEST", destinations=(uuid4(),), classifications=("Public",), **extra)
        status, result = self.request("PUT", "/v1/data-egress-policies/" + str(policy.id),
            {"expected_revision": None, "policy": policy.model_dump(mode="json")})
        assert status == 200, result
        return policy


@contextmanager
def catalog_pg(monkeypatch):
    with owned_postgres() as target:
        dsn = target.dsn
        for runner in (setup.MigrationRunner, setup.OrganizationMigrationRunner,
            setup.RoleMigrationRunner, setup.AccessMigrationRunner, setup.BusinessMigrationRunner,
            setup.RuntimeMigrationRunner, setup.PublicationMigrationRunner,
            setup.AgentMigrationRunner,
            setup.ModelGovernanceMigrationRunner, setup.EgressMigrationRunner):
            runner(dsn).up()
        secured = setup.secured_fixture.__wrapped__(dsn)
        setup.grant_modeling(secured)
        role = secured.roles.create_role(code="catalog-reader", name="Owned catalog fixture")
        secured.roles.assign_user(role.id, secured.reader_id)
        rules = tuple(setup.PermissionPolicy(uuid4(), role.id, setup.PermissionDomain.PLATFORM,
            action, resource, setup.DecisionEffect.ALLOW, scope=DataScope.ALL, environment=env)
            for env, resource, actions in (
                ("TEST", "model_registry", ("create", "read", "update", "disable")),
                ("PROD", "model_registry", ("create",)),
                ("TEST", "data_egress_policy", ("read", "update"))) for action in actions)
        with monkeypatch.context() as local:
            local.setenv("PLATFORM_DATABASE_URL", dsn)
            app = create_app(access_application=secured.access)
        case = CatalogPg(target, dsn, secured, app, role, rules)
        case.grant(rules)
        yield case
