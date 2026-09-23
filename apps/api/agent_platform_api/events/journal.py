from typing import Protocol

from .delivery import EventEnvelope


class EventJournalRepository(Protocol):
    def record(self, event: EventEnvelope) -> None: ...


class EventJournalConsumer:
    """Version-1 local observation journal; it grants no permission or Business transition."""

    name = "platform-event-journal"
    version = 1

    def __init__(self, repository: EventJournalRepository) -> None:
        self.repository = repository

    def consume(self, event: EventEnvelope) -> None:
        self.repository.record(EventEnvelope.model_validate(event.model_dump(mode="json")))
