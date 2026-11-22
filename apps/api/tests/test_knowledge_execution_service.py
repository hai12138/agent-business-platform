"""Normal application commands without transport; current authority uses real service checks."""

from contextlib import nullcontext
from datetime import timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_knowledge_execution_authority import Fixture as AuthorityFixture

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError  # noqa: E402
from agent_platform_api.content.execution_domain import BudgetUsage, ExecutionError, ExecutionState
from agent_platform_api.content.execution_service import (
    ConfirmKnowledgeBudget,
    NormalKnowledgeService,
    StartKnowledgeCommand,
)


class Fixture(AuthorityFixture):
    def __init__(self):
        super().__init__()
        self.actor = Subject(id=self.budget.owner_id, kind=SubjectKind.HUMAN)
        self.content.repository.published_coverage = Mock(return_value=None)
        self.admins: set = set()
        real_require = self.content.require

        def require(actor, resource, *rest):
            if resource == "installation_admin" and actor.id not in self.admins:
                raise AccessDeniedError()
            return real_require(actor, resource, *rest)

        self.content.require = require
        self.generation = self.configurations.repository.generation.return_value
        self.generation.id = self.budget.generation_id
        self.generation.asset_id = self.command.asset_id
        self.budgets = {}
        self.commands = {}
        self.states = {}
        self.repository.transaction = nullcontext
        self.repository.budget_receipt = lambda owner, key: next(
            (b for b in self.budgets.values() if b.owner_id == owner and b.idempotency_key == key),
            None,
        )
        self.repository.budget = lambda identity: self.budgets[identity]
        self.repository.usage = lambda identity: BudgetUsage(
            requests=0, input_bytes=0, tokens=0, cost_minor=0
        )
        self.repository.save_budget = self.save_budget
        self.repository.receipt = lambda actor, asset, key: next(
            (
                c
                for c in self.commands.values()
                if (c.actor_id, c.asset_id, c.idempotency_key) == (actor, asset, key)
            ),
            None,
        )
        self.repository.enqueue = self.enqueue
        self.repository.command = lambda identity: self.commands[identity]
        self.repository.state = lambda identity: self.states[identity]
        self.launch = Mock()
        self.service = NormalKnowledgeService(self.authority, self.launch)

    def save_budget(self, budget, asset):
        assert asset == self.generation.asset_id
        self.budgets[budget.id] = budget
        return budget

    def enqueue(self, command, delegated=False):
        self.delegated = delegated
        self.commands[command.id] = command
        self.states[command.id] = ExecutionState(
            command_id=command.id, revision=1, status="queued", created_at=self.repository.now()
        )
        return command

    def confirm(self):
        offer = self.service.offer(
            self.command.asset_id, self.generation.id, "process", self.actor, uuid4()
        )
        body = ConfirmKnowledgeBudget(
            generation_id=self.generation.id,
            kind="process",
            offer_digest=offer.digest(),
            limit=self.budget.limit,
            expires_at=self.budget.expires_at,
            idempotency_key=uuid4(),
        )
        return body, self.service.confirm_budget(self.command.asset_id, body, self.actor, uuid4())

    def start(self):
        _, budget = self.confirm()
        body = StartKnowledgeCommand(
            generation_id=self.generation.id,
            budget_id=budget.id,
            kind="process",
            idempotency_key=uuid4(),
        )
        return body, self.service.start(self.command.asset_id, body, self.actor, uuid4())


def test_offer_confirmation_and_command_are_separate_original_receipts():
    f = Fixture()
    body, budget = f.confirm()
    assert len(f.budgets) == 1 and not f.commands
    f.launch.assert_not_called()
    assert f.service.confirm_budget(f.command.asset_id, body, f.actor, uuid4()) == budget
    assert len(f.budgets) == 1
    assert (
        f.service.budget_receipt(f.command.asset_id, body.idempotency_key, f.actor, uuid4())
        == budget
    )
    payload = budget.model_dump_json()
    assert all(
        k not in payload for k in ("credential", "endpoint", "owner_id", "allowed_addresses")
    )
    request = StartKnowledgeCommand(
        generation_id=f.generation.id, budget_id=budget.id, kind="process", idempotency_key=uuid4()
    )
    result = f.service.start(f.command.asset_id, request, f.actor, uuid4())
    assert result.state.status == "queued" and len(f.commands) == 1
    assert f.service.start(f.command.asset_id, request, f.actor, uuid4()) == result
    assert (
        f.service.receipt(f.command.asset_id, request.idempotency_key, f.actor, uuid4()) == result
    )
    f.launch.assert_called_once_with(result.command.id)
    f.credentials.resolve_for_use.assert_not_called()


def test_expired_budget_receipt_does_not_renew_or_require_model_authority():
    f = Fixture()
    body, budget = f.confirm()
    f.repository.now.return_value = f.budget.expires_at + timedelta(seconds=1)
    f.models.get.side_effect = AssertionError("reading a receipt is not model use")
    result = f.service.budget_receipt(f.command.asset_id, body.idempotency_key, f.actor, uuid4())
    assert result.expired and result.expires_at == budget.expires_at
    assert len(f.budgets) == 1


def test_same_key_different_budget_or_command_rejected_without_launch():
    f = Fixture()
    body, _ = f.confirm()
    with pytest.raises(ExecutionError, match="idempotency"):
        f.service.confirm_budget(
            f.command.asset_id,
            body.model_copy(update={"expires_at": body.expires_at + timedelta(seconds=1)}),
            f.actor,
            uuid4(),
        )
    command, _ = f.start()
    with pytest.raises(ExecutionError, match="idempotency"):
        f.service.start(
            f.command.asset_id, command.model_copy(update={"limit": 4}), f.actor, uuid4()
        )
    assert f.launch.call_count == 1


def test_changed_installed_credential_changes_offer_without_exposing_it():
    f = Fixture()
    offer = f.service.offer(f.command.asset_id, f.generation.id, "process", f.actor, uuid4())
    f.authority.installed = f.installed.model_copy(
        update={"model": f.budget.model.model_copy(update={"credential_generation": uuid4()})}
    )
    changed = f.service.offer(f.command.asset_id, f.generation.id, "process", f.actor, uuid4())
    assert changed.digest() != offer.digest()
    assert "credential_generation" not in changed.model_dump_json()


@pytest.mark.parametrize("change", ["owner", "source", "model", "ceiling", "expired"])
def test_invalid_confirmation_saves_no_budget(change):
    f = Fixture()
    offer = f.service.offer(f.command.asset_id, f.generation.id, "process", f.actor, uuid4())
    body = ConfirmKnowledgeBudget(
        generation_id=f.generation.id,
        kind="process",
        offer_digest=offer.digest(),
        limit=f.budget.limit,
        expires_at=f.budget.expires_at,
        idempotency_key=uuid4(),
    )
    if change == "owner":
        f.actor = Subject(id=uuid4(), kind=SubjectKind.HUMAN)
    elif change == "source":
        f.asset.revision += 1
    elif change == "model":
        f.model_record.disabled = True
    elif change == "ceiling":
        body = body.model_copy(
            update={"limit": body.limit.model_copy(update={"max_requests": 999})}
        )
    else:
        f.repository.now.return_value = body.expires_at
    with pytest.raises(ExecutionError):
        f.service.confirm_budget(f.command.asset_id, body, f.actor, uuid4())
    assert not f.budgets
    f.launch.assert_not_called()


def test_old_command_read_after_new_draft_and_expiry_never_dispatches():
    f = Fixture()
    body, result = f.start()
    f.asset.revision = 2
    f.repository.now.return_value = f.budget.expires_at + timedelta(days=1)
    f.launch.reset_mock()
    assert f.service.read(f.command.asset_id, result.command.id, f.actor, uuid4()) == result
    assert f.service.receipt(f.command.asset_id, body.idempotency_key, f.actor, uuid4()) == result
    f.launch.assert_not_called()
    with pytest.raises(ExecutionError, match="budget"):
        f.service.resume(f.command.asset_id, result.command.id, f.actor, uuid4())
    f.launch.assert_not_called()


def test_other_human_cannot_read_private_command_by_known_id():
    f = Fixture()
    _, result = f.start()
    with pytest.raises(ExecutionError, match="not_found"):
        f.service.read(
            f.command.asset_id,
            result.command.id,
            Subject(id=uuid4(), kind=SubjectKind.HUMAN),
            uuid4(),
        )


def test_disabled_source_blocks_receipt_disclosure():
    f = Fixture()
    body, _ = f.start()
    f.asset.disabled = True
    with pytest.raises(ExecutionError, match="context_changed"):
        f.service.receipt(f.command.asset_id, body.idempotency_key, f.actor, uuid4())


def test_published_source_cannot_be_processed_again_with_another_key():
    f = Fixture()
    body, result = f.start()
    f.content.repository.published_coverage.return_value = ()
    assert f.service.start(f.command.asset_id, body, f.actor, uuid4()) == result
    with pytest.raises(ExecutionError, match="already_published"):
        f.service.start(
            f.command.asset_id,
            body.model_copy(update={"idempotency_key": uuid4()}),
            f.actor,
            uuid4(),
        )
    assert f.launch.call_count == 1 and len(f.commands) == 1


def test_classification_is_offer_bound_and_retained_in_confirmed_budget():
    f = Fixture()
    original = f.service.offer(f.command.asset_id, f.generation.id, "process", f.actor, uuid4())
    f.authority.installed = f.installed.model_copy(update={"classification": "Public"})
    changed = f.service.offer(f.command.asset_id, f.generation.id, "process", f.actor, uuid4())
    assert original.digest() != changed.digest()
    # Current policy behavior is covered in the authority tests; inspect this persistence boundary.
    f.authority.require = Mock()
    _, view = f.confirm()
    assert f.budgets[view.id].classification == "Public"
    assert f.authority.require.call_args.args[1].classification == "Public"


def _body(f, offer, **changes):
    return ConfirmKnowledgeBudget(
        generation_id=f.generation.id,
        kind=offer.kind,
        offer_digest=offer.digest(),
        limit=f.budget.limit,
        expires_at=f.budget.expires_at,
        idempotency_key=uuid4(),
    ).model_copy(update=changes)


def test_installation_admin_can_offer_and_confirm_while_the_budget_stays_model_owned():
    from agent_platform_api.content.execution_publication import NormalKnowledgePublications

    f = Fixture()
    admin = Subject(id=uuid4(), kind=SubjectKind.HUMAN)
    f.admins.add(admin.id)
    publications = Mock(spec=NormalKnowledgePublications)
    publications.by_version.return_value = Mock(id=uuid4(), generation_id=f.generation.id)
    f.authority.publications = publications
    offer = f.service.offer(f.command.asset_id, f.generation.id, "retrieve", admin, uuid4())
    body = _body(f, offer, kind="retrieve", audience="authorized_knowledge_readers")
    view = f.service.confirm_budget(f.command.asset_id, body, admin, uuid4())
    saved = f.budgets[view.id]
    assert saved.owner_id == f.authority.installed.model.owner_id != admin.id
    assert saved.audience == "authorized_knowledge_readers" and saved.kind == "retrieve"


def test_non_admin_non_owner_is_still_refused_and_the_owner_still_works():
    f = Fixture()
    stranger = Subject(id=uuid4(), kind=SubjectKind.HUMAN)
    with pytest.raises(ExecutionError, match="knowledge_budget_owner_required"):
        f.service.offer(f.command.asset_id, f.generation.id, "process", stranger, uuid4())
    offer = f.service.offer(f.command.asset_id, f.generation.id, "process", f.actor, uuid4())
    with pytest.raises(ExecutionError, match="knowledge_budget_owner_required"):
        f.service.confirm_budget(f.command.asset_id, _body(f, offer), stranger, uuid4())
    assert not f.budgets
    view = f.service.confirm_budget(f.command.asset_id, _body(f, offer), f.actor, uuid4())
    assert f.budgets[view.id].owner_id == f.actor.id


def test_budget_lifetime_is_at_most_ninety_days():
    f = Fixture()
    offer = f.service.offer(f.command.asset_id, f.generation.id, "process", f.actor, uuid4())
    assert offer.max_lifetime_seconds == 7776000
    now = f.repository.now.return_value
    ok = _body(f, offer, expires_at=now + timedelta(seconds=7776000))
    assert (
        f.service.confirm_budget(f.command.asset_id, ok, f.actor, uuid4()).expires_at
        == ok.expires_at
    )
    too_long = _body(f, offer, expires_at=now + timedelta(seconds=7776001))
    with pytest.raises(ExecutionError, match="knowledge_budget_expired"):
        f.service.confirm_budget(f.command.asset_id, too_long, f.actor, uuid4())


def test_installation_admin_confirms_a_process_budget_and_starts_processing_as_itself():
    f = Fixture()
    admin = Subject(id=uuid4(), kind=SubjectKind.HUMAN)
    f.admins.add(admin.id)
    offer = f.service.offer(f.command.asset_id, f.generation.id, "process", admin, uuid4())
    view = f.service.confirm_budget(f.command.asset_id, _body(f, offer), admin, uuid4())
    saved = f.budgets[view.id]
    assert saved.owner_id == f.authority.installed.model.owner_id != admin.id
    assert saved.audience == "owner" and saved.kind == "process"
    request = StartKnowledgeCommand(
        generation_id=f.generation.id, budget_id=saved.id, kind="process", idempotency_key=uuid4()
    )
    result = f.service.start(f.command.asset_id, request, admin, uuid4())
    assert result.command.actor_id == admin.id and f.delegated is True
    f.launch.assert_called_once()


def test_non_admin_non_owner_cannot_start_against_an_owner_budget():
    f = Fixture()
    _body_, budget = f.confirm()
    stranger = Subject(id=uuid4(), kind=SubjectKind.HUMAN)
    request = StartKnowledgeCommand(
        generation_id=f.generation.id, budget_id=budget.id, kind="process", idempotency_key=uuid4()
    )
    with pytest.raises(ExecutionError, match="knowledge_budget_context"):
        f.service.start(f.command.asset_id, request, stranger, uuid4())
    assert not f.commands
    result = f.service.start(f.command.asset_id, request, f.actor, uuid4())
    assert result.command.actor_id == f.actor.id and f.delegated is False
