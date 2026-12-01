"""Tenancy for the suite: every test runs inside an explicit tenant view, and migration-based
fixture schemas get the tenant column the real schema has (tenant_fixtures).

A test module that manages tenancy itself sets `MANAGES_TENANCY = True`."""

from __future__ import annotations

from collections.abc import Iterator
from contextvars import ContextVar
from typing import Any

import pytest
from tenant_fixtures import TEST_TENANT, apply_test_tenancy, drop_stubbed_businesses

from agent_platform_api.authorization import tenancy
from agent_platform_api.authorization.tenancy import TenantView
from agent_platform_api.persistence import connection as platform_connection_module

_TEST_VIEW = TenantView(frozenset({TEST_TENANT}), TEST_TENANT)


@pytest.fixture(autouse=True)
def _tenancy(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if getattr(request.module, "MANAGES_TENANCY", False):
        yield
        return
    original = platform_connection_module._checkout

    def checkout(dsn: str, *args: Any, **kwargs: Any) -> Any:
        apply_test_tenancy(dsn)
        return original(dsn, *args, **kwargs)

    monkeypatch.setattr(platform_connection_module, "_checkout", checkout)
    # The default (not a per-context set) so worker threads of in-process HTTP clients see the
    # same explicit tenant; a view set by AccessApplication.authenticated still wins inside.
    monkeypatch.setattr(
        tenancy,
        "_view",
        ContextVar("tenant_view", default=_TEST_VIEW),
    )
    yield
    drop_stubbed_businesses()
