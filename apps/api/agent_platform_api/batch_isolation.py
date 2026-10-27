"""One bounded worker round. A domain rejection skips that item; it is not a retry."""

from uuid import UUID


class RejectedItem:
    """Identity and outcome only. No error text, grant or provider detail."""

    __slots__ = ("id", "status")

    def __init__(self, identifier: UUID) -> None:
        self.id = identifier
        self.status = "rejected"


class IsolatedBatch(tuple):
    """Successful results stay indexable. Rejections are a separate id/status list."""

    rejected: tuple[RejectedItem, ...]

    def __new__(
        cls, succeeded: tuple[object, ...], rejected: tuple[RejectedItem, ...]
    ) -> "IsolatedBatch":
        batch = super().__new__(cls, succeeded)
        batch.rejected = rejected
        return batch


def isolate_batch(
    page, run, domain: tuple[type[BaseException], ...], *, limit: int
) -> IsolatedBatch:
    succeeded: list[object] = []
    rejected: list[RejectedItem] = []
    seen: set[UUID] = set()
    for item in page:
        if item.id in seen or len(seen) >= limit:
            break
        seen.add(item.id)
        try:
            succeeded.append(run(item))
        except domain:
            rejected.append(RejectedItem(item.id))
        except Exception:
            raise
    return IsolatedBatch(tuple(succeeded), tuple(rejected))


def run_round(fetch, run, domain: tuple[type[BaseException], ...], limit: int) -> IsolatedBatch:
    """Fetch by creation cursor. A domain rejection advances the cursor; other errors stop."""
    succeeded: list[object] = []
    rejected: list[RejectedItem] = []
    seen: set[UUID] = set()
    after: UUID | None = None
    while len(seen) < limit:
        fresh = tuple(item for item in fetch(limit - len(seen), after) if item.id not in seen)
        if not fresh:
            break
        batch = isolate_batch(fresh, run, domain, limit=limit - len(seen))
        succeeded.extend(batch)
        rejected.extend(batch.rejected)
        processed = len(batch) + len(batch.rejected)
        seen.update(item.id for item in fresh[:processed])
        after = fresh[processed - 1].id
        if processed < len(fresh):
            break
    return IsolatedBatch(tuple(succeeded), tuple(rejected))
