class ModelingError(ValueError):
    """A public modeling invariant was not met; no partial fact mutation."""


class RevisionConflict(ModelingError):
    def __init__(self, expected: int, actual: int) -> None:
        self.expected, self.actual = expected, actual
        super().__init__("draft_revision_conflict")


class BusinessNotFound(ModelingError):
    pass
