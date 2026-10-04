from agent_platform_api.events.delivery import EventEnvelope
from agent_platform_api.events.journal import EventJournalConsumer


class ModelMetadataConsumer(EventJournalConsumer):
    """Explicit local observation receipt only; no model activation or external side effect."""

    name = "model-metadata-journal"
    version = 1

    def consume(self, event: EventEnvelope) -> None:
        if (
            event.stream != "model_governance"
            or event.payload.get("schema") != "model-governance.v1"
        ):
            raise ValueError("unsupported_metadata_event")
        super().consume(event)
