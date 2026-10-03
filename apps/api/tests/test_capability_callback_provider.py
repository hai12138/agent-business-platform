import hashlib
import hmac
import json
from typing import Literal
from uuid import uuid4

import pytest

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.capability.contracts import (
    CapabilityContract,
    CapabilityReference,
    EventContract,
    ProviderReference,
    ResultVerification,
    ValueSchema,
)
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.capability.provider import ProviderRequest
from agent_platform_api.integrations.callback import CallbackVerifier, EventProvider
from agent_platform_api.integrations.configuration import CallbackBinding
from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver


@pytest.mark.parametrize("kind", ["Event", "Action"])
def test_signed_callback_binds_exact_source_capability_service_and_freshness(
    monkeypatch: pytest.MonkeyPatch, kind: Literal["Event", "Action"]
) -> None:
    service_id, secret_ref = uuid4(), uuid4()
    binding = CallbackBinding(
        id=uuid4(),
        source_id=uuid4(),
        revision=1,
        environment="TEST",
        service_identity_id=service_id,
        signing_credential_ref=secret_ref,
    )
    provider = ProviderReference(source_id=binding.source_id, binding_id=binding.id, revision=1)
    reference = CapabilityReference(capability_id=uuid4(), version=1)
    contract = CapabilityContract(
        kind=kind,
        semantics="Controlled external completion notification",
        side_effect="external_event" if kind == "Event" else "external_write",
        risk="low",
        classification="Internal",
        authorization_action="subscribe" if kind == "Event" else "action",
        provider=provider
        if kind == "Event"
        else ProviderReference(source_id=uuid4(), binding_id=uuid4(), revision=1),
        environment="TEST",
        input_schema=ValueSchema(type="object"),
        output_schema=ValueSchema(
            type="object",
            properties={"complete": ValueSchema(type="boolean")},
            required=("complete",),
        ),
        intent="async",
        timeout_seconds=5,
        event=EventContract.model_validate(
            {
                "name": "effect.completed",
                **(
                    {"callback_provider": provider.model_dump(mode="json")}
                    if kind == "Action"
                    else {}
                ),
            }
        ),
        idempotency="none" if kind == "Event" else "provider_key",
        verification=None
        if kind == "Event"
        else ResultVerification(field_path=("complete",), expected=True),
    )
    body = json.dumps(
        {
            "schema_version": "1",
            "event_id": str(uuid4()),
            "invocation_id": str(uuid4()),
            "capability": reference.model_dump(mode="json"),
            "provider": provider.model_dump(mode="json"),
            "environment": "TEST",
            "name": "effect.completed",
            "output": {"complete": True},
        }
    ).encode()
    secret = "disposable-callback-fixture-key-only"
    monkeypatch.setenv("S4_CALLBACK_FIXTURE_SECRET", secret)
    credentials = EnvironmentCredentialResolver(
        {(secret_ref, "TEST"): ("callback_secret", "S4_CALLBACK_FIXTURE_SECRET")}
    )
    verifier = CallbackVerifier(binding, credentials)
    signature = hmac.new(secret.encode(), b"1800000000." + body, hashlib.sha256).hexdigest()
    actor = Subject(service_id, SubjectKind.SERVICE)
    event = verifier.verify(
        reference=reference,
        contract=contract,
        body=body,
        timestamp="1800000000",
        signature=signature,
        actor=actor,
        now_epoch=1800000000,
    )
    assert event.output == {"complete": True}
    assert str(event.invocation_id) == json.loads(body)["invocation_id"]
    assert secret not in repr(credentials.resolve(secret_ref, "TEST"))
    if kind == "Event":
        result = EventProvider(binding, credentials).execute(
            contract,
            ProviderRequest(
                invocation_id=event.invocation_id,
                trace_id=uuid4(),
                idempotency_key=str(event.invocation_id),
                input={},
            ),
        )
        assert result.outcome == "pending"
        assert result.output == {}
    for bad_body, bad_actor, epoch, bad_reference in (
        (body.replace(b"true", b"false"), actor, 1800000000, reference),
        (body, Subject(service_id, SubjectKind.HUMAN), 1800000000, reference),
        (body, Subject(uuid4(), SubjectKind.SERVICE), 1800000000, reference),
        (body, actor, 1800000301, reference),
        (body, actor, 1799999999, reference),
        (
            body,
            actor,
            1800000000,
            CapabilityReference(capability_id=reference.capability_id, version=2),
        ),
    ):
        with pytest.raises(CapabilityError):
            verifier.verify(
                reference=bad_reference,
                contract=contract,
                body=bad_body,
                timestamp="1800000000",
                signature=signature,
                actor=bad_actor,
                now_epoch=epoch,
            )
    changed = json.loads(body)
    changed["provider"]["revision"] = 2
    extra = json.loads(body)
    extra["business_id"] = str(uuid4())
    malformed = json.loads(body)
    malformed["output"] = {"complete": "yes"}
    for invalid in (
        json.dumps(changed).encode(),
        json.dumps(extra).encode(),
        json.dumps(malformed).encode(),
        body[:-1] + b',"environment":"TEST"}',
    ):
        signed = hmac.new(secret.encode(), b"1800000000." + invalid, hashlib.sha256).hexdigest()
        with pytest.raises(CapabilityError):
            verifier.verify(
                reference=reference,
                contract=contract,
                body=invalid,
                timestamp="1800000000",
                signature=signed,
                actor=actor,
                now_epoch=1800000000,
            )
    monkeypatch.delenv("S4_CALLBACK_FIXTURE_SECRET")
    with pytest.raises(CapabilityError, match="callback_credential_unavailable"):
        verifier.verify(
            reference=reference,
            contract=contract,
            body=body,
            timestamp="1800000000",
            signature=signature,
            actor=actor,
            now_epoch=1800000000,
        )
