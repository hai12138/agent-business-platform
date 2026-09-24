class PublicationError(ValueError):
    """Stable platform publication rejection code; never provider details."""


class AgentError(ValueError):
    """Stable Agent authoring/runtime rejection; no provider-private details."""
