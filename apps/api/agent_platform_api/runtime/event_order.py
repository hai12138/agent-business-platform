"""Stable chronology with recorded causes preceding their effects."""

import heapq
from collections.abc import Iterable
from uuid import UUID

from .domain import RuntimeConflict, RuntimeEvent


def causal_order(events: Iterable[RuntimeEvent]) -> tuple[RuntimeEvent, ...]:
    visible = {event.id: event for event in events}
    children: dict[UUID, list[UUID]] = {}
    roots = []
    for event in visible.values():
        if event.cause_event_id in visible:
            children.setdefault(event.cause_event_id, []).append(event.id)
        else:
            roots.append((event.occurred_at, event.id))
    heapq.heapify(roots)
    ordered = []
    while roots:
        _, identifier = heapq.heappop(roots)
        ordered.append(visible[identifier])
        for child in children.get(identifier, []):
            heapq.heappush(roots, (visible[child].occurred_at, child))
    if len(ordered) != len(visible):
        raise RuntimeConflict("event_causality_conflict")
    return tuple(ordered)
