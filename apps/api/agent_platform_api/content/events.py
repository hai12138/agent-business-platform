from agent_platform_api.events.delivery import EventEnvelope
from agent_platform_api.events.journal import EventJournalConsumer


class ContentConsumer(EventJournalConsumer):
    """Explicit local journal only: never starts parsing, indexing or provider calls."""

    name = "content-journal"
    version = 1

    def consume(self, event: EventEnvelope) -> None:
        if event.stream != "content" or event.payload.get("schema") != "content.v1":
            raise ValueError("unsupported_content_event")
        super().consume(event)
