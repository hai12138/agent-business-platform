from uuid import uuid4

from agent_platform_api.provider_execution import approval_issue


def test_the_issue_is_remembered_cleared_and_goes_stale(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    identity = uuid4()
    assert approval_issue.read(identity) is None
    approval_issue.note(identity, approval_issue.code_for("model"))
    assert approval_issue.read(identity) == "model_id_unsupported"
    assert approval_issue.code_for("endpoint") == "model_configuration_unsupported"
    approval_issue.clear(identity)
    assert approval_issue.read(identity) is None
    approval_issue.note(identity, "model_id_unsupported")
    monkeypatch.setattr(approval_issue, "STALE_SECONDS", -1.0)
    assert approval_issue.read(identity) is None
