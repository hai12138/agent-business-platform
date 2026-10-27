"""One bounded worker round. A domain rejection skips that item; it is not a retry."""

from collections.abc import Callable, Iterator
from uuid import UUID


class RejectedItem:
    """Identity and outcome only. No error text, grant or provider detail."""

    __slots__ = ("id", "status")

    def __init__(self, identifier: UUID) -> None:
        self.id = identifier
        self.status = "rejected"


class IsolatedBatch[T]:
    """Successful results stay indexable. Rejections are a separate id/status list."""

    def __init__(
        self, succeeded: tuple[T, ...], rejected: tuple[RejectedItem, ...]
    ) -> None:
        self._items = succeeded
        self.rejected = rejected

    def __iter__(self) -> Iterator[T]:
        return iter(self._items)

    def __getitem__(self, index: int) -> T:
        return self._items[index]

    def __len__(self) -> int:
        return len(self._items)

    def __eq__(self, other: object) -> bool:
        return self._items == other


def isolate_batch[T](
    page, run: Callable[..., T], domain: tuple[type[BaseException], ...], *, limit: int
) -> IsolatedBatch[T]:
    succeeded: list[T] = []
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


def run_round[T](
    fetch, run: Callable[..., T], domain: tuple[type[BaseException], ...], limit: int
) -> IsolatedBatch[T]:
    """Fetch by creation cursor. A domain rejection advances the cursor; other errors stop."""
    succeeded: list[T] = []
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
