"""Closed management projections; windows accept already-authorized rows only."""
from collections.abc import Iterable
from itertools import islice
from typing import Annotated, Self

from pydantic import Field, model_validator

from .domain import Definition
from .policy_definition import PolicyHead, PolicyVersion
from .policy_impact import PolicyImpactItem

Limit = Annotated[int, Field(strict=True, ge=1, le=100)]
Offset = Annotated[int, Field(strict=True, ge=0)]


class Window(Definition):
    limit: Limit = 20
    offset: Offset = 0


class PolicyDetail(Definition):
    head: PolicyHead
    selected: PolicyVersion

    @model_validator(mode="after")
    def same_parent(self) -> Self:
        if (self.head.id, self.head.business_id) != (
            self.selected.policy_id, self.selected.business_id
        ) or self.selected.version > self.head.current_version:
            raise ValueError("inconsistent_policy_detail")
        return self


class PolicyListItem(Definition):
    head: PolicyHead
    name: str = Field(min_length=1, max_length=160)


class Page[T](Definition):
    items: tuple[T, ...]
    limit: Limit
    offset: Offset
    next_offset: Offset | None

    @model_validator(mode="after")
    def continuation(self) -> Self:
        if len(self.items) > self.limit or (self.next_offset is not None and (
            len(self.items) != self.limit or self.next_offset != self.offset + len(self.items)
        )):
            raise ValueError("invalid_policy_page")
        return self


class PolicyPage(Page[PolicyListItem]):
    pass


class VersionPage(Page[PolicyVersion]):
    pass


class ImpactPage(Page[PolicyImpactItem]):
    head: PolicyHead


def visible_page[T](rows: Iterable[T], window: Window) -> Page[T]:
    # Iterate without raw-store offsets or retaining all hidden/visible rows in memory.
    iterator = iter(rows)
    for _ in range(window.offset):
        if next(iterator, None) is None:
            return Page(items=(), **window.model_dump(), next_offset=None)
    items = tuple(islice(iterator, window.limit + 1))
    more = len(items) > window.limit
    return Page(items=items[:window.limit], **window.model_dump(),
                next_offset=window.offset + window.limit if more else None)
