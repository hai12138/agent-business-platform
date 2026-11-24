from collections.abc import Callable
from time import monotonic
from uuid import UUID

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import SubjectKind
from agent_platform_api.identity.domain import LifecycleStatus

from .domain import AccountLabel, AccountLabelError, AccountReader, AccountSource, username


class AccountLabels:
    def __init__(
        self,
        access: AccessApplication,
        source: AccountSource,
        reader: AccountReader | None = None,
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self.access, self.source, self.reader, self.clock = access, source, reader, clock

    def read(self, user_ids: tuple[UUID, ...]) -> tuple[AccountLabel, ...]:
        if (
            not 1 <= len(user_ids) <= 10
            or any(not isinstance(value, UUID) for value in user_ids)
            or len(set(user_ids)) != len(user_ids)
        ):
            raise ValueError("invalid_account_label_ids")
        actor = self.access.current_subject()
        if actor.kind is not SubjectKind.HUMAN:
            raise AccountLabelError("human_required")
        human = self.access.repository.user(actor.id)
        if human is None or human.status is not LifecycleStatus.ENABLED:
            raise AccountLabelError("access_denied")
        enabled: list[UUID] = []
        deleted: set[UUID] = set()
        for user_id in user_ids:
            if user_id != actor.id:
                decision = self.access.decide("read", "platform_user", user_id)
                if decision.decision_code == "engine_unavailable":
                    raise AccountLabelError("account_labels_unavailable", 503)
                if not decision.allowed:
                    raise AccountLabelError("access_denied")
            target = human if user_id == actor.id else self.access.repository.user(user_id)
            if target is None:
                raise AccountLabelError("access_denied")
            if target.status is LifecycleStatus.ENABLED:
                enabled.append(user_id)
            elif target.status is LifecycleStatus.DELETED:
                deleted.add(user_id)
        # Bindings and external sources are never read before the entire batch is authorized.
        bindings: dict[UUID, str] = {}
        values: dict[str, str | None] = {}
        if self.reader is not None:
            for user_id in enabled:
                subject = self.source.subject(user_id)
                if subject is not None:
                    bindings[user_id] = subject
            if bindings:
                deadline = self.clock() + 5.0
                try:
                    values = self.reader.read(tuple(bindings.values()), deadline)
                except Exception:
                    # This boundary contains only IdP reads, never platform database reads.
                    values = {}
                if self.clock() >= deadline or not isinstance(values, dict):
                    values = {}
        names: dict[UUID, str | None] = {}
        for user_id in deleted:
            if self.access.decide("read", "platform_user_profile", user_id).allowed:
                names[user_id] = username(self.source.profile_name(user_id))
        return tuple(
            AccountLabel(user_id, names.get(user_id), deleted=True)
            if user_id in deleted
            else AccountLabel(
                user_id, username(values.get(bindings[user_id])) if user_id in bindings else None
            )
            for user_id in user_ids
        )
