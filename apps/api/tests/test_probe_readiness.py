"""Readiness and preview cannot dispatch, resolve secrets or write an admission."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from pydantic import SecretStr, ValidationError
from test_model_credentials import Fixture
from test_probe_confirmation import fixture

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.model_credentials.domain import CredentialError, ProvisionCredential
from agent_platform_api.provider_execution.readiness import ProbeDiagnostics, ProbeSetupInput


class Metadata:
    def ids(self, *args):
        return ()


class Egress:
    def policies(self):
        return ()


def configured():
    case = Fixture(synthetic=False)
    _, record, _, _, _, _ = fixture()
    case.repository.record = record
    return case, ProbeDiagnostics(case.service, Metadata(), Egress(), None)


def test_reports_all_independent_missing_conditions_without_secret_or_network():
    case, diagnostics = configured()
    with patch("socket.socket", side_effect=AssertionError("no sockets")):
        report = diagnostics.read(case.repository.record.id, case.actor)
    codes = {item.key: item.code for item in report.checks}
    assert codes == {
        "model": "ready",
        "credential": "credential_missing",
        "permission": "permission_requires_credential",
        "runtime": "probe_runtime_not_loaded",
        "profile": "probe_profile_missing_or_expired",
        "binding": "model_policy_binding_missing",
        "egress": "missing_mandatory_policy",
    }
    assert not report.ready and case.repository.persisted == [] and not case.repository.tests
    assert case.transport.calls == 0


def test_readiness_retains_current_read_authority():
    case, diagnostics = configured()
    case.authority.denied.add(("model_credential", "read"))
    with pytest.raises(AccessDeniedError):
        diagnostics.read(case.repository.record.id, case.actor)
    assert case.repository.persisted == []


def command(revision):
    return ProbeSetupInput(
        expected_revision=revision,
        currency="USD",
        per_call_minor_units=1,
        total_minor_units=2,
        attempt_limit=2,
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )


def test_preview_binds_current_revision_and_never_grants_or_dispatches():
    case, diagnostics = configured()
    row = case.repository.record
    with patch("socket.socket", side_effect=AssertionError("no sockets")):
        result = diagnostics.preview(row.id, command(row.revision), case.actor)
    assert result.status == "draft_not_applied"
    assert not result.writes_model_policy and not result.grants_egress and not result.dispatches
    assert result.registry_revision == row.revision and result.credential_generation is None
    assert result.endpoint == row.configuration.endpoint
    assert case.repository.persisted == [] and case.transport.calls == 0
    with pytest.raises(CredentialError, match="credential_revision_conflict"):
        diagnostics.preview(row.id, command(row.revision + 1), case.actor)
    case.repository.record = row.model_copy(update={"disabled": True})
    with pytest.raises(CredentialError):
        diagnostics.preview(row.id, command(row.revision), case.actor)


@pytest.mark.parametrize(
    "patch",
    [
        {"attempt_limit": 101},
        {"per_call_minor_units": 3},
        {"expires_at": datetime.now(UTC) - timedelta(seconds=1)},
        {"endpoint": "https://unapproved.invalid"},
        {"currency": "invented"},
    ],
)
def test_preview_closed_and_bounded_input(patch):
    with pytest.raises(ValidationError):
        ProbeSetupInput.model_validate(command(1).model_dump() | patch)


def test_configured_profile_binding_egress_and_permission_are_independent():
    from types import SimpleNamespace
    from uuid import uuid4

    from agent_platform_api.business.domain import ResourceReference
    from agent_platform_api.capability.egress import EgressPolicy
    from agent_platform_api.model_governance.domain import PolicyConfiguration

    case, _ = configured()
    policy, _, _, _, _, _ = fixture()
    row = case.repository.record
    binding = row.model_copy(
        update={
            "id": uuid4(),
            "configuration": PolicyConfiguration(
                name="Synthetic probe",
                scope="platform",
                pool="platform_ai",
                environment="TEST",
                bindings={
                    "business_modeling": ResourceReference(
                        resource_id=row.id, version=str(row.revision)
                    )
                },
                data_location="cloud",
                cloud_fallback=False,
            ),
        }
    )

    class Metadata:
        def ids(self, *args):
            return (binding.id,)

        def get(self, *args):
            return binding

    egress_policy = EgressPolicy(
        id=uuid4(),
        revision=1,
        scope="platform",
        environment="TEST",
        destinations=(policy.destination.resource_id,),
        classifications=("Public",),
    )
    probe = SimpleNamespace(
        closed=False,
        policy=lambda _registry_id: policy,
        access=SimpleNamespace(require=lambda operation: None),
    )
    diagnostics = ProbeDiagnostics(
        case.service, Metadata(), SimpleNamespace(policies=lambda: (egress_policy,)), probe
    )

    def codes():
        return {item.key: item.code for item in diagnostics.read(row.id, case.actor).checks}

    assert codes()["binding"] == "ready" and codes()["profile"] == "ready"
    assert codes()["egress"] == "allowed" and "budget" not in codes()

    def denied(operation):
        raise AccessDeniedError()

    probe.access.require = denied
    assert codes()["permission"] == "connection_test_denied"
    probe.policy = lambda _registry_id: policy.model_copy(
        update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}
    )
    assert codes()["profile"] == "probe_profile_missing_or_expired"
    assert not case.repository.persisted and not case.repository.tests and case.transport.calls == 0


def test_readiness_ready_has_no_cumulative_budget_check():
    """A10: every remaining check ready yields ready=true; no budget key exists."""
    from types import SimpleNamespace
    from uuid import uuid4

    from agent_platform_api.business.domain import ResourceReference
    from agent_platform_api.capability.egress import EgressPolicy
    from agent_platform_api.model_governance.domain import PolicyConfiguration

    case, _ = configured()
    policy, _, _, _, _, _ = fixture()
    provisioned = case.repository.record
    case.service.provision(
        provisioned.id,
        ProvisionCredential(
            expected_revision=provisioned.revision,
            secret=SecretStr("synthetic-only-not-a-real-key"),
            reason="synthetic readiness setup",
            idempotency_key=uuid4(),
        ),
        case.actor,
        uuid4(),
    )
    row = case.repository.record
    binding = row.model_copy(
        update={
            "id": uuid4(),
            "configuration": PolicyConfiguration(
                name="Synthetic probe",
                scope="platform",
                pool="platform_ai",
                environment="TEST",
                bindings={
                    "business_modeling": ResourceReference(
                        resource_id=row.id, version=str(row.revision)
                    )
                },
                data_location="cloud",
                cloud_fallback=False,
            ),
        }
    )

    class Metadata:
        def ids(self, *args):
            return (binding.id,)

        def get(self, *args):
            return binding

    egress_policy = EgressPolicy(
        id=uuid4(),
        revision=1,
        scope="platform",
        environment="TEST",
        destinations=(policy.destination.resource_id,),
        classifications=("Public",),
    )
    probe = SimpleNamespace(
        closed=False,
        policy=lambda _registry_id: policy,
        access=SimpleNamespace(require=lambda operation: None),
    )
    diagnostics = ProbeDiagnostics(
        case.service, Metadata(), SimpleNamespace(policies=lambda: (egress_policy,)), probe
    )
    report = diagnostics.read(row.id, case.actor)
    codes = {item.key: item.code for item in report.checks}
    assert set(codes) == {
        "model",
        "credential",
        "permission",
        "runtime",
        "profile",
        "binding",
        "egress",
    }
    assert report.ready and all(item.status == "ready" for item in report.checks)
