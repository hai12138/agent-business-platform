from dataclasses import asdict, replace
from uuid import UUID

import pytest
from test_security_directory_service import ACTOR, NOW, Fixture

from agent_platform_api.account_labels.domain import AccountLabelError
from agent_platform_api.account_labels.service import AccountLabels
from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.domain import DecisionEffect, Subject, SubjectKind
from agent_platform_api.identity.domain import LifecycleStatus, PlatformUser

OTHER = UUID(int=200)


class Source:
    def __init__(self) -> None:
        self.calls: list[UUID] = []
        self.values = {ACTOR: "actor-account", OTHER: "other-account"}
        self.fail = False
        self.names: dict[UUID, str | None] = {}

    def profile_name(self, user_id: UUID) -> str | None:
        return self.names.get(user_id)

    def subject(self, user_id: UUID) -> str | None:
        self.calls.append(user_id)
        if self.fail:
            raise RuntimeError("private database detail")
        return self.values.get(user_id)


class Reader:
    def __init__(self, timer: list[float]) -> None:
        self.timer, self.finish, self.fail = timer, 10.0, False
        self.calls: list[tuple[tuple[str, ...], float]] = []
        self.values = {"actor-account": "用戶Admin", "other-account": "用戶Admin"}

    def read(self, subjects: tuple[str, ...], deadline: float) -> dict[str, str | None]:
        self.calls.append((subjects, deadline))
        self.timer[0] = self.finish
        if self.fail:
            raise OSError("private IdP detail")
        return dict(self.values)


class Harness:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.facts = Fixture(monkeypatch)
        self.facts.store.user_rows[OTHER] = PlatformUser(OTHER, LifecycleStatus.ENABLED, NOW, NOW)
        self.facts.fact("platform_user", OTHER, owner=Subject(OTHER, SubjectKind.HUMAN))
        self.timer = [10.0]
        self.source, self.reader = Source(), Reader(self.timer)
        self.service = AccountLabels(
            self.facts.access, self.source, self.reader, clock=lambda: self.timer[0]
        )


@pytest.fixture
def h(monkeypatch: pytest.MonkeyPatch) -> Harness:
    return Harness(monkeypatch)


def test_self_needs_no_grant_and_other_uses_exact_current_authority(h: Harness) -> None:
    with h.facts.access.authenticated("human"):
        own = h.service.read((ACTOR,))[0]
        assert asdict(own) == {"platform_user_id": ACTOR, "username": "用戶Admin", "deleted": False}
        assert own.status == "available"
        h.facts.grant("platform_user")
        labels = h.service.read((OTHER, ACTOR))
        assert [item.platform_user_id for item in labels] == [OTHER, ACTOR]
        assert labels[0].username == labels[1].username
    assert h.reader.calls[-1] == (("other-account", "actor-account"), 15.0)
    assert all(item.resource_type == "platform_user" for item in h.facts.store.audits)


@pytest.mark.parametrize("reason", ["no_grant", "deny", "missing", "service", "disabled"])
def test_rejection_precedes_all_binding_and_reader_calls(h: Harness, reason: str) -> None:
    if reason != "no_grant":
        h.facts.grant("platform_user")
    if reason == "deny":
        h.facts.grant("platform_user", effect=DecisionEffect.DENY)
    if reason == "missing":
        del h.facts.store.user_rows[OTHER]
    if reason == "disabled":
        h.facts.store.user_rows[ACTOR] = replace(
            h.facts.store.user_rows[ACTOR], status=LifecycleStatus.DISABLED
        )
    with h.facts.access.authenticated("machine" if reason == "service" else "human"):
        with pytest.raises(AccountLabelError) as error:
            h.service.read((ACTOR, OTHER))
    assert error.value.status_code == 403
    assert str(OTHER) not in str(error.value)
    assert h.source.calls == h.reader.calls == []


def test_engine_failure_is_unavailable_and_not_an_ordinary_denial(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failed_engine(*args: object, **kwargs: object) -> None:
        raise RuntimeError("private engine detail")

    monkeypatch.setattr(h.facts.access.authorization, "authorize", failed_engine)
    with h.facts.access.authenticated("human"), pytest.raises(AccountLabelError) as error:
        h.service.read((ACTOR, OTHER))
    assert (error.value.status_code, error.value.code) == (503, "account_labels_unavailable")
    assert h.source.calls == h.reader.calls == []


@pytest.mark.parametrize("ids", [(), (ACTOR, ACTOR), tuple(UUID(int=i) for i in range(11))])
def test_invalid_batch_is_rejected_before_sources(h: Harness, ids: tuple[UUID, ...]) -> None:
    with h.facts.access.authenticated("human"), pytest.raises(ValueError):
        h.service.read(ids)
    assert h.source.calls == h.reader.calls == []


@pytest.mark.parametrize("name", ["", " x", "x ", "x\x85", "x\u202e", "x\ud800", "x" * 257])
def test_invalid_username_is_unavailable_without_normalization(h: Harness, name: str) -> None:
    h.reader.values["actor-account"] = name
    with h.facts.access.authenticated("human"):
        label = h.service.read((ACTOR,))[0]
    assert label.username is None and label.status == "unavailable"


@pytest.mark.parametrize("state", ["disabled_target", "missing_source", "reader_failure", "late"])
def test_source_failures_never_produce_stale_labels(h: Harness, state: str) -> None:
    h.facts.grant("platform_user")
    if state == "disabled_target":
        h.facts.store.user_rows[OTHER] = replace(
            h.facts.store.user_rows[OTHER], status=LifecycleStatus.DISABLED
        )
    elif state == "missing_source":
        h.source.values.clear()
    elif state == "reader_failure":
        h.reader.fail = True
    else:
        h.reader.finish = 15.1
    with h.facts.access.authenticated("human"):
        assert h.service.read((OTHER,))[0].username is None
    if state in ("disabled_target", "missing_source"):
        assert h.reader.calls == []


def test_disabled_reader_still_authorizes_and_storage_failure_is_not_hidden(h: Harness) -> None:
    service = AccountLabels(h.facts.access, h.source)
    with h.facts.access.authenticated("human"):
        assert service.read((ACTOR,))[0].status == "unavailable"
        with pytest.raises(AccountLabelError):
            service.read((OTHER,))
    assert h.source.calls == []
    h.source.fail = True
    with h.facts.access.authenticated("human"), pytest.raises(RuntimeError, match="database"):
        h.service.read((ACTOR,))


def test_unauthenticated_service_call_has_no_source_access(h: Harness) -> None:
    with pytest.raises(AuthenticationError):
        h.service.read((ACTOR,))
    assert h.source.calls == h.reader.calls == []


def test_authorization_storage_failure_propagates_before_sources(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failed_audit(*args: object) -> None:
        raise RuntimeError("audit storage unavailable")

    monkeypatch.setattr(h.facts.store, "append_audit", failed_audit)
    with h.facts.access.authenticated("human"), pytest.raises(RuntimeError, match="storage"):
        h.service.read((OTHER,))
    assert h.source.calls == h.reader.calls == []


def test_deleted_person_keeps_the_profile_name_and_never_reads_the_idp(h: Harness) -> None:
    h.facts.store.user_rows[OTHER] = PlatformUser(OTHER, LifecycleStatus.DELETED, NOW, NOW)
    h.source.names[OTHER] = "已删除的姓名"
    with (
        h.facts.authenticated_human()
        if hasattr(h.facts, "authenticated_human")
        else h.facts.access.authenticated("human")
    ):
        h.facts.grant("platform_user")
        h.facts.fact("platform_user_profile", OTHER, owner=Subject(OTHER, SubjectKind.HUMAN))
        h.facts.grant("platform_user_profile")
        label = h.service.read((OTHER,))[0]
    assert (label.status, label.username) == ("deleted", "已删除的姓名")
    assert h.reader.calls == [] and h.source.calls == []


def test_deleted_person_without_profile_read_has_no_name_and_disabled_is_unchanged(
    h: Harness,
) -> None:
    h.facts.store.user_rows[OTHER] = PlatformUser(OTHER, LifecycleStatus.DELETED, NOW, NOW)
    h.source.names[OTHER] = "不应出现"
    with h.facts.access.authenticated("human"):
        h.facts.grant("platform_user")
        assert (h.service.read((OTHER,))[0].status, h.service.read((OTHER,))[0].username) == (
            "deleted",
            None,
        )
        h.facts.store.user_rows[OTHER] = PlatformUser(OTHER, LifecycleStatus.DISABLED, NOW, NOW)
        label = h.service.read((OTHER,))[0]
    assert (label.status, label.username) == ("unavailable", None)
