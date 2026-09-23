import hashlib
import hmac
import json
from uuid import uuid4

import pytest
from capability_fixtures import query_contract

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.capability.contracts import CapabilityContract, CapabilityReference
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.integrations.callback import CallbackVerifier
from agent_platform_api.integrations.configuration import CallbackBinding
from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver


def test_signed_candidate_fixture_cannot_be_used_as_business_callback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, machine, credential, run_id = uuid4(), uuid4(), uuid4(), uuid4()
    reference = CapabilityReference(capability_id=uuid4(), version=1)
    binding = CallbackBinding(
        id=uuid4(),
        source_id=source,
        revision=1,
        environment="TEST",
        service_identity_id=machine,
        signing_credential_ref=credential,
    )
    data = query_contract(source).model_dump(mode="json")
    data.update(
        kind="Event",
        side_effect="external_event",
        authorization_action="subscribe",
        intent="async",
        event={"name": "fixture.completed"},
        provider={"source_id": str(source), "binding_id": str(binding.id), "revision": 1},
    )
    contract = CapabilityContract.model_validate(data)
    secret = "disposable-candidate-fixture-only"
    monkeypatch.setenv("S4_CANDIDATE_EVENT_SECRET", secret)
    verifier = CallbackVerifier(
        binding,
        EnvironmentCredentialResolver(
            {(credential, "TEST"): ("callback_secret", "S4_CANDIDATE_EVENT_SECRET")}
        ),
    )
    payload = {
        "purpose": "contract_test",
        "test_run_id": str(run_id),
        "event_id": str(uuid4()),
        "capability": reference.model_dump(mode="json"),
        "provider": contract.provider.model_dump(mode="json"),
        "environment": "TEST",
        "name": "fixture.completed",
        "output": {},
    }
    body = json.dumps(payload).encode()
    signature = hmac.new(secret.encode(), b"1800000000." + body, hashlib.sha256).hexdigest()
    result = verifier.verify_test(
        run_id=run_id,
        reference=reference,
        contract=contract,
        body=body,
        timestamp="1800000000",
        signature=signature,
        now_epoch=1800000000,
    )
    assert result.test_run_id == run_id and result.output == {}
    with pytest.raises(CapabilityError):
        verifier.verify(
            reference=reference,
            contract=contract,
            body=body,
            timestamp="1800000000",
            signature=signature,
            now_epoch=1800000000,
            actor=Subject(machine, SubjectKind.SERVICE),
        )
    for changed_run, changed_signature, now in (
        (uuid4(), signature, 1800000000),
        (run_id, "0" * 64, 1800000000),
        (run_id, signature, 1800000301),
    ):
        with pytest.raises(CapabilityError):
            verifier.verify_test(
                run_id=changed_run,
                reference=reference,
                contract=contract,
                body=body,
                timestamp="1800000000",
                signature=changed_signature,
                now_epoch=now,
            )
