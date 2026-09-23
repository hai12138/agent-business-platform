class CapabilityError(ValueError):
    """Safe, platform-owned error; never contains provider responses or credentials."""


class CapabilityConflict(CapabilityError):
    pass


class CapabilityNotFound(CapabilityError):
    pass


class CapabilityUnavailable(CapabilityError):
    pass
