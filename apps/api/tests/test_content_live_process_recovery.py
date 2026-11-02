"""Synthetic immutable facts: recovery never executes or modifies a retained command."""

import copy
from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4, uuid5

import pytest
from test_content_provider_broker import material
from test_content_provider_workload_g import seed

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.live_publication_domain import (
    ProcessLive,
    PublicationCommand,
    PublicationReceipt,
    VerifyProcess,
)
from agent_platform_api.content.live_v2_service import LiveV2Service
from agent_platform_api.content_provider.g_domain import OwnerConsent
from agent_platform_api.persistence import content_live_command_repository as guards
from agent_platform_api.persistence import content_live_process_recovery as recovery
from agent_platform_api.persistence import content_live_publication_repository as publications


def records():
    original = seed(material("document_embedding")).consent
    body = ProcessLive(
        operation="process",
        generation_id=original.offer.generation_id,
        expected_revision=1,
        idempotency_key=original.offer.command_key,
        budget=original.confirmed,
    )
    requested = digest(
        {"asset": original.offer.asset_id, "body": body.model_dump(mode="json", exclude={"budget"})}
    )
    offer = original.offer.model_copy(update={"request_digest": requested})
    confirmed = original.confirmed.model_copy(update={"offer_digest": offer.digest()})
    consent = OwnerConsent.model_validate(
        original.model_copy(
            update={
                "offer": offer,
                "confirmed": confirmed,
            }
        ).model_dump()
    )
    body = body.model_copy(update={"budget": confirmed})
    command = PublicationCommand(
        id=uuid4(),
        asset_id=offer.asset_id,
        actor_id=offer.actor_id,
        trace_id=uuid4(),
        request_digest=requested,
        body=body,
        qualification_id=uuid4(),
        created_at=consent.created_at,
    )
    result = PublicationReceipt(
        id=command.id,
        asset_id=command.asset_id,
        generation_id=body.generation_id,
        operation="process",
        idempotency_key=body.idempotency_key,
        status="pending_verification",
        diagnostic_code="live_dispatch_unknown",
    )
    return command, result, consent


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class Facts:
    """Query-only storage seam; any write or unrecognized query fails the test."""

    def __init__(self):
        self.command, self.result, self.consent = records()
        self.raw_command = self.command.model_dump(mode="json")
        self.raw_result = self.result.model_dump(mode="json")
        self.raw_consent = self.consent.model_dump(mode="json")
        self.claimed = True
        self.has_result = True
        self.consent_count = 1
        self.journal_keys = set()
        self.admissions = set()
        self.operations = set()
        self.links = set()
        self.policies = set()
        self.legacy_pending = False
        self.extra_pending = None
        self.fail = False
        self.reads = []

    def execute(self, query, params=()):
        assert query.startswith("SELECT ")
        self.reads.append(query)
        if self.fail:
            raise RuntimeError("synthetic unavailable read")
        if query.startswith("SELECT c.payload,r.payload"):
            if params != (self.command.id, self.command.asset_id, self.command.actor_id):
                return Cursor([])
            return Cursor(
                [(self.raw_command, self.raw_result)]
                if self.claimed
                and self.has_result
                and self.raw_command["body"]["operation"] == "process"
                else []
            )
        if query.startswith("SELECT payload FROM platform_content_provider.g_consent"):
            assert params == (str(self.command.actor_id), str(self.command.body.idempotency_key))
            return Cursor([(self.raw_consent,)] * self.consent_count)
        if query.startswith("SELECT NOT EXISTS"):
            register, queue, claim, qualification, operation, consent, policy = params
            return Cursor(
                [
                    (
                        not (
                            self.journal_keys.intersection((register, queue, claim))
                            or qualification in self.admissions
                            or operation in self.operations
                            or consent in self.links
                            or policy in self.policies
                        ),
                    )
                ]
            )
        if query.startswith("SELECT to_regclass"):
            return Cursor([(params[0],)])
        if query.startswith("SELECT c.id FROM platform_content.live_command "):
            return Cursor([(uuid4(),)] if self.legacy_pending else [])
        if query.startswith("SELECT c.id FROM platform_content.live_publication_command "):
            result = [(self.command.id,)]
            if self.extra_pending is not None:
                result.append((self.extra_pending,))
            return Cursor(result)
        if query.startswith("SELECT payload FROM platform_content.live_publication_result"):
            assert params == (self.command.id,)
            return Cursor([(self.raw_result,)] if self.has_result else [])
        raise AssertionError(query)

    @contextmanager
    def connection(self, _dsn):
        yield self

    def proof(self):
        return recovery.process_entry_not_committed(
            "synthetic",
            self.command.id,
            self.command.asset_id,
            self.command.actor_id,
        )


@pytest.fixture
def facts(monkeypatch):
    value = Facts()
    for module in (recovery, guards, publications):
        monkeypatch.setattr(module, "platform_connection", value.connection)
    return value


def test_original_result_unchanged_and_all_protocol_guards_share_proof(facts):
    original = copy.deepcopy((facts.raw_command, facts.raw_result, facts.raw_consent))
    repository = publications.PostgresPublicationRepository("synthetic")
    assert facts.proof()
    observed = repository.effective_publication_outcome(facts.command)
    assert (observed.status, observed.diagnostic_code, observed.result) == (
        "blocked",
        "live_execution_unavailable",
        None,
    )
    assert repository.publication_outcome(facts.command.id) == facts.result
    for kind in (guards.PostgresLiveCommandRepository, publications.PostgresPublicationRepository):
        kind("synthetic").require_no_pending(facts.command.asset_id, facts.command.actor_id)
    assert original == (facts.raw_command, facts.raw_result, facts.raw_consent)
    assert all(query.startswith("SELECT ") for query in facts.reads)


def test_later_same_generation_command_entry_cannot_revive_old_unknown(facts):
    assert facts.proof()
    later, _, consent = records()
    # Other commands' facts may now exist for this generation; original correlations stay absent.
    facts.journal_keys.update(uuid5(later.id, action) for action in ("register", "queue", "claim"))
    facts.admissions.add(later.qualification_id)
    facts.operations.add(later.qualification_id)
    facts.links.add(consent.id)
    facts.policies.add(consent.policy.id)
    assert facts.proof()
    guards.PostgresLiveCommandRepository("synthetic").require_no_pending(
        facts.command.asset_id,
        facts.command.actor_id,
    )


@pytest.mark.parametrize(
    "partial", ["register", "queue", "claim", "admission", "operation", "link", "policy"]
)
def test_any_original_partial_entry_keeps_unknown_and_lock(facts, partial):
    if partial in ("register", "queue", "claim"):
        facts.journal_keys.add(uuid5(facts.command.id, partial))
    else:
        target = {
            "admission": facts.admissions,
            "operation": facts.operations,
            "link": facts.links,
            "policy": facts.policies,
        }[partial]
        target.add(
            facts.consent.id
            if partial == "link"
            else facts.consent.policy.id
            if partial == "policy"
            else facts.command.qualification_id
        )
    assert not facts.proof()
    assert (
        publications.PostgresPublicationRepository("synthetic").effective_publication_outcome(
            facts.command
        )
        == facts.result
    )
    with pytest.raises(ContentError, match="live_pending_command"):
        guards.PostgresLiveCommandRepository("synthetic").require_no_pending(
            facts.command.asset_id,
            facts.command.actor_id,
        )


@pytest.mark.parametrize(
    "attribute,value",
    [
        ("claimed", False),
        ("has_result", False),
        ("consent_count", 0),
        ("consent_count", 2),
    ],
)
def test_running_unclaimed_or_missing_ambiguous_consent_never_proves_no_effect(
    facts, attribute, value
):
    setattr(facts, attribute, value)
    assert not facts.proof()


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", str(uuid4())),
        ("asset_id", str(uuid4())),
        ("generation_id", str(uuid4())),
        ("idempotency_key", str(uuid4())),
        ("operation", "verify_process"),
        ("status", "accepted"),
        ("diagnostic_code", "live_evidence_changed"),
        ("result", {}),
        ("schema_version", "content-live/1"),
    ],
)
def test_only_exact_retained_unknown_receipt_qualifies(facts, field, value):
    facts.raw_result[field] = value
    assert not facts.proof()


@pytest.mark.parametrize("field", ["id", "actor_id", "asset_id", "request_digest"])
def test_mismatched_command_or_canonical_digest_rejects(facts, field):
    facts.raw_command[field] = "f" * 64 if field == "request_digest" else str(uuid4())
    assert not facts.proof()


def test_other_operation_cannot_use_process_proof(facts):
    facts.raw_command["body"] = VerifyProcess(
        operation="verify_process",
        generation_id=facts.command.body.generation_id,
        expected_revision=1,
        idempotency_key=facts.command.body.idempotency_key,
    ).model_dump(mode="json")
    assert not facts.proof()


@pytest.mark.parametrize(
    "field", ["actor_id", "asset_id", "generation_id", "command_key", "request_digest"]
)
def test_consent_exact_scope_required_even_if_query_returned_a_row(facts, field):
    facts.raw_consent["offer"][field] = "e" * 64 if field == "request_digest" else str(uuid4())
    assert not facts.proof()


def test_failed_read_does_not_become_empty_evidence(facts):
    facts.fail = True
    with pytest.raises(RuntimeError, match="unavailable read"):
        facts.proof()


@pytest.mark.parametrize("other", ["legacy", "publication"])
def test_one_recovered_command_cannot_unlock_another_pending_command(facts, other):
    if other == "legacy":
        facts.legacy_pending = True
    else:
        facts.extra_pending = uuid4()
    with pytest.raises(ContentError, match="live_pending_command"):
        guards.PostgresLiveCommandRepository("synthetic").require_no_pending(
            facts.command.asset_id,
            facts.command.actor_id,
        )


def test_receipt_rechecks_current_authority_before_projection_and_never_launches(facts):
    current = {"allowed": True}
    checks = []

    def asset_authority(asset, actor, trace):
        assert asset == facts.command.asset_id and actor.id == facts.command.actor_id
        checks.append("asset")
        if not current["allowed"]:
            raise AccessDeniedError("synthetic revoked")

    def generation_authority(asset, generation, actor, trace):
        assert generation == facts.command.body.generation_id
        checks.append("generation")

    repository = publications.PostgresPublicationRepository("synthetic")
    repository.publication_command_by_key = lambda asset, actor, key: facts.command
    service = object.__new__(LiveV2Service)
    service.repository = repository
    service.content = SimpleNamespace(
        repository=SimpleNamespace(transaction=lambda: facts.connection("synthetic"))
    )
    service.commands = SimpleNamespace(_asset=asset_authority)
    service.live = SimpleNamespace(_authorize=generation_authority)
    service.launch = lambda _: pytest.fail("receipt must never launch a worker")
    actor = Subject(id=facts.command.actor_id, kind=SubjectKind.HUMAN)
    receipt = service.receipt(
        facts.command.asset_id, facts.command.body.idempotency_key, actor, uuid4()
    )
    assert receipt.status == "blocked" and checks == ["asset", "generation"]
    read_count = len(facts.reads)
    current["allowed"] = False
    with pytest.raises(AccessDeniedError):
        service.receipt(facts.command.asset_id, facts.command.body.idempotency_key, actor, uuid4())
    assert len(facts.reads) == read_count
    assert facts.raw_result == facts.result.model_dump(mode="json")
