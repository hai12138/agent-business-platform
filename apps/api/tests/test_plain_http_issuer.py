"""A plain-HTTP installation names an http issuer only when it opts in (PLATFORM_INSECURE_HTTP=1)."""

from __future__ import annotations

import pytest

from agent_platform_api.authentication.keycloak import validate_keycloak_issuer

ISSUER = "http://192.168.6.149:18090/auth/realms/abp"


def test_http_issuer_needs_the_explicit_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PLATFORM_INSECURE_HTTP", raising=False)
    with pytest.raises(ValueError):
        validate_keycloak_issuer(ISSUER)
    monkeypatch.setenv("PLATFORM_INSECURE_HTTP", "1")
    validate_keycloak_issuer(ISSUER)
    with pytest.raises(ValueError):
        validate_keycloak_issuer("ftp://192.168.6.149/auth/realms/abp")
    validate_keycloak_issuer("https://ai.example.com/auth/realms/abp")


def test_https_issuers_are_unchanged_without_the_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PLATFORM_INSECURE_HTTP", raising=False)
    validate_keycloak_issuer("https://ai.example.com/auth/realms/abp")
