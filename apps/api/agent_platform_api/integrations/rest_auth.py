"""REST authentication parts shared by the capability provider and the dataset row reader."""

from __future__ import annotations

import base64

from .configuration import RestBinding
from .credentials import CredentialMaterial, CredentialPort, CredentialUnavailable

_FORBIDDEN = "\r\n\x00"


def _clean(value: str | None) -> str:
    if not value or any(char in value for char in _FORBIDDEN):
        raise CredentialUnavailable()
    return value


def auth_parts(
    binding: RestBinding, credentials: CredentialPort | None
) -> tuple[dict[str, str], list[tuple[str, str]]]:
    """(headers, query pairs) that carry the binding's credential; raises CredentialUnavailable."""
    if binding.authentication == "none":
        return {}, []
    if credentials is None or binding.credential_ref is None:
        raise CredentialUnavailable()
    secret: CredentialMaterial = credentials.resolve(binding.credential_ref, binding.environment)
    if binding.authentication == "bearer":
        return {"Authorization": "Bearer " + _clean(secret.bearer_token)}, []
    if binding.authentication == "api_key":
        value = _clean(secret.api_key)
        name = binding.api_key_name or secret.api_key_name or ""
        where = binding.api_key_in or secret.api_key_in or "header"
        if not name or any(not (c.isalnum() or c in "-_") for c in name):
            raise CredentialUnavailable()
        return ({name: value}, []) if where == "header" else ({}, [(name, value)])
    user, password = _clean(secret.basic_username), secret.basic_password or ""
    if ":" in user or any(char in password for char in _FORBIDDEN):
        raise CredentialUnavailable()
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": "Basic " + token}, []
