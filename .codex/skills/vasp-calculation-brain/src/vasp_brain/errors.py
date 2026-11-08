"""Errors used by the VASP brain package."""


class ContractError(ValueError):
    """Raised when a handoff object is missing required fields or is invalid."""


class UnsupportedSyntaxError(ValueError):
    """Raised only by strict parser callers that reject unsupported syntax."""
