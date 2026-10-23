"""Actual HTTP/authorization/domain; synthetic identity and transactional persistence only."""
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from dsh_integration_support import (
    FIXTURE_TOKEN,
    FixtureVerifier,
    MemoryAccessRepository,
    MemoryAnalystRepository,
    MemoryBusinessRepository,
    MemoryDirectory,
    MemoryState,
)
from test_access_http import access_request, bearer

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.resources import UnavailableResourceCatalog
from agent_platform_api.business.service import ModelingService
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.egress_modeling_catalog import EgressModelingResourceCatalog
from agent_platform_api.main import create_app
from agent_platform_api.model_governance.domain import MetadataRecord
from agent_platform_api.model_governance.modeling_catalog import ModelModelingResourceCatalog
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)


class BusinessStore(MemoryBusinessRepository):
    def __init__(self, state):
        super().__init__(state)
        self.frozen = []

    def versions(self, business_id):
        return tuple(v for v in self.frozen if v.business_id == business_id)

    def store_version(self, version):
        self.frozen.append(version)

    def version(self, business_id, version_id):
        return next(v for v in self.versions(business_id) if v.id == version_id)


def scenario(monkeypatch):
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    actor, role, state = Subject(uuid4(), SubjectKind.HUMAN), uuid4(), MemoryState()
    security = MemoryAccessRepository(state, role)
    security.policies = tuple(PermissionPolicy(
        uuid4(), role, PermissionDomain.PLATFORM, action, kind, DecisionEffect.ALLOW,
        environment="TEST",
    ) for kind, actions in (
        ("business_definition", ("create", "read", "propose", "confirm", "bind", "freeze")),
        ("model_registry", ("read",)), ("data_egress_policy", ("read",)),
    ) for action in actions)
    access = AccessApplication(security, MemoryDirectory(state, actor, role), FixtureVerifier(),
                               AuthorizationService(CasbinAuthorizationEngine()), "TEST")
    models = Mock(spec=PostgresModelGovernanceRepository)
    models.dsn = "synthetic"
    models.transaction.side_effect = state.transaction
    now = datetime.now(UTC)
    models.get.return_value = MetadataRecord(
        id=uuid4(), revision=1, selected_revision=1, actor_id=actor.id, trace_id=uuid4(),
        reason="synthetic", created_at=now, updated_at=now,
        configuration=dict(name="Model", provider="fixture", model_id="synthetic",
                           endpoint="https://example.invalid", type="Chat", location="cloud",
                           environment="TEST"),
    )
    models.modeling_candidates.return_value = (models.get.return_value.id,)
    egress = Mock(spec=PostgresEgressRepository)
    egress.transaction.side_effect = state.transaction
    egress.policies.return_value = (EgressPolicy(
        id=uuid4(), revision=1, scope="platform", environment="TEST", destinations=(uuid4(),),
        classifications=("Internal",),
    ),)
    catalog = EgressModelingResourceCatalog(ModelModelingResourceCatalog(
        UnavailableResourceCatalog(), ModelGovernanceService(models, access)), access, egress)
    repository = BusinessStore(state)
    service = ModelingService(repository, catalog=catalog)
    app = create_app(access_application=access)
    app.state.modeling_service = service
    app.state.analyst_application = AnalystApplication(
        ModelingApplication(access, service), MemoryAnalystRepository(state))
    def request(method, path, body=None):
        return access_request(app, method, path, body, bearer(FIXTURE_TOKEN))
    return SimpleNamespace(app=app, request=request, models=models, egress=egress, service=service,
                           security=security, actor=actor, repository=repository, state=state)
