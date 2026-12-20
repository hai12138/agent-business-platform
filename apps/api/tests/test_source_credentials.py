# ruff: noqa: E501, F811
"""Page-entered source credentials (AES-GCM, own key, audit on reveal) and pinned network permits."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import psycopg
import pytest
from pydantic import ValidationError
from test_analytics_postgres import ADMIN
from test_datasets import drop_database, new_database

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.http import _route
from agent_platform_api.capability.errors import (
    CapabilityConflict,
    CapabilityNotFound,
    CapabilityUnavailable,
)
from agent_platform_api.integrations import source_key
from agent_platform_api.integrations.api import reveal_credential
from agent_platform_api.integrations.application import IntegrationApplication
from agent_platform_api.integrations.configuration import MysqlBinding
from agent_platform_api.integrations.credential_catalog import IntegrationCredentialCatalog
from agent_platform_api.integrations.credential_store import (
    MASK,
    CompositeCredentialResolver,
    SecretInput,
    SourceCredentialStore,
)
from agent_platform_api.integrations.credentials import (
    CredentialMaterial,
    CredentialUnavailable,
    EnvironmentCredentialResolver,
)
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory, NetworkPermit
from agent_platform_api.integrations.network_permits import NetworkPermitStore, PermitInput
from agent_platform_api.integrations.settings import CredentialSetting
from agent_platform_api.integrations.source_key import SourceKey, SourceKeyError

ROOT = Path(__file__).resolve().parents[3]
UP15 = (ROOT / "migrations/platform/0015_integration_sources.up.sql").read_text()
UP171 = (ROOT / "migrations/platform/0171_source_credentials_and_permits.up.sql").read_text()
DOWN171 = (ROOT / "migrations/platform/0171_source_credentials_and_permits.down.sql").read_text()


@pytest.fixture
def lab() -> Iterator[SimpleNamespace]:
    assert ADMIN is not None
    name, dsn = new_database("srccred")
    try:
        with psycopg.connect(dsn) as c:
            c.execute(UP15)
            c.execute(UP171)
            source = uuid.uuid4()
            c.execute(
                "INSERT INTO platform_integration.sources VALUES (%s,1,%s)",
                (
                    source,
                    psycopg.types.json.Jsonb(
                        {"id": str(source), "revision": 1, "kind": "postgresql", "enabled": True}
                    ),
                ),
            )
        key = SourceKey(uuid.uuid4(), os.urandom(32))
        yield SimpleNamespace(
            dsn=dsn,
            source=source,
            key=key,
            store=SourceCredentialStore(dsn, key),
            actor=uuid.uuid4(),
        )
    finally:
        drop_database(name)


def secret(**values: Any) -> SecretInput:
    return SecretInput.model_validate(values)


SECRETS = {
    "database_password": secret(password="pg-pass-123"),
    "bearer": secret(token="tok-abc-xyz"),
    "api_key": secret(value="key-777", name="X-Key", **{"in": "header"}),
    "basic": secret(username="service", password="s3cret!"),
}


def test_every_kind_is_encrypted_masked_and_resolves_to_runtime_material(
    lab: SimpleNamespace,
) -> None:
    for kind, body in SECRETS.items():
        view = lab.store.create(
            name=f"凭据-{kind}",
            kind=kind,
            secret=body,
            source_id=lab.source,
            actor_id=lab.actor,
            trace_id=uuid.uuid4(),
        )
        assert view.revision == 1 and view.kind == kind
        encoded = view.model_dump_json()
        for plain in ("pg-pass-123", "tok-abc-xyz", "key-777", "s3cret!"):
            assert plain not in encoded
        with psycopg.connect(lab.dsn) as c:
            nonce, blob, hint = c.execute(
                "SELECT nonce, ciphertext, public_hint::text FROM platform_integration.credentials WHERE id = %s",
                (view.id,),
            ).fetchone()
        assert (
            all(
                plain.encode() not in bytes(blob) and plain not in hint
                for plain in ("pg-pass-123", "tok-abc-xyz", "key-777", "s3cret!")
            )
            and len(bytes(nonce)) == 12
        )
        material = lab.store.resolve(view.id, "TEST")
        expected = {
            "database_password": CredentialMaterial(database_password="pg-pass-123"),
            "bearer": CredentialMaterial(bearer_token="tok-abc-xyz"),
            "api_key": CredentialMaterial(
                api_key="key-777", api_key_name="X-Key", api_key_in="header"
            ),
            "basic": CredentialMaterial(basic_username="service", basic_password="s3cret!"),
        }[kind]
        assert material == expected
    listed = {v.kind: v for v in lab.store.by_kind(None)}
    assert listed["basic"].masked == {"password": MASK, "username": "service"} and listed[
        "bearer"
    ].masked == {"token": MASK}
    assert listed["api_key"].masked == {"value": MASK, "name": "X-Key", "in": "header"} and listed[
        "database_password"
    ].masked == {"password": MASK}
    assert [v.kind for v in lab.store.by_kind("bearer")] == ["bearer"]


def test_a_secret_must_be_complete_and_clean(lab: SimpleNamespace) -> None:
    def make(kind: str, body: SecretInput) -> Any:
        return lab.store.create(
            name="x",
            kind=kind,
            secret=body,
            source_id=None,
            actor_id=lab.actor,
            trace_id=uuid.uuid4(),
        )

    for kind, body in (
        ("basic", secret(username="u")),
        ("bearer", secret()),
        ("database_password", secret(token="t")),
        ("api_key", secret(value="v", name="X")),
    ):
        with pytest.raises(CapabilityConflict, match="credential_secret_(incomplete|invalid)"):
            make(kind, body)
    for kind, body in (
        ("bearer", secret(token="a\nb")),
        ("basic", secret(username="a:b", password="p")),
        ("database_password", secret(password="p\x00")),
    ):
        with pytest.raises(CapabilityConflict, match="credential_secret_invalid"):
            make(kind, body)
    with pytest.raises(ValidationError):
        secret(name="bad name!")
    with psycopg.connect(lab.dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_integration.credentials").fetchone()[0] == 0


def test_replace_bumps_the_revision_keeps_the_masked_view_and_each_reveal_is_recorded(
    lab: SimpleNamespace,
) -> None:
    view = lab.store.create(
        name="口令",
        kind="bearer",
        secret=SECRETS["bearer"],
        source_id=lab.source,
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    replaced = lab.store.replace(
        view.id,
        secret=secret(token="new-token"),
        name="新口令",
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    assert (replaced.revision, replaced.name) == (
        2,
        "新口令",
    ) and "new-token" not in replaced.model_dump_json()
    assert lab.store.resolve(view.id, "TEST").bearer_token == "new-token"
    first = lab.store.reveal(view.id, actor_id=lab.actor, trace_id=uuid.uuid4())
    other = uuid.uuid4()
    second = lab.store.reveal(view.id, actor_id=other, trace_id=uuid.uuid4())
    assert first.secret == {"token": "new-token"} == second.secret and first.revision == 2
    assert [(e["action"], e["revision"]) for e in lab.store.events(view.id)] == [
        ("created", 1),
        ("replaced", 2),
        ("revealed", 2),
        ("revealed", 2),
    ]
    assert lab.store.events(view.id)[-1]["actor_id"] == other
    with psycopg.connect(lab.dsn) as c, pytest.raises(psycopg.Error, match="immutable"):
        c.execute("UPDATE platform_integration.credential_events SET action = 'created'")
    with psycopg.connect(lab.dsn) as c, pytest.raises(psycopg.Error, match="immutable"):
        c.execute("DELETE FROM platform_integration.credential_events")
    with pytest.raises(CapabilityNotFound):
        lab.store.reveal(uuid.uuid4(), actor_id=lab.actor, trace_id=uuid.uuid4())
    with pytest.raises(CapabilityNotFound):
        lab.store.replace(
            uuid.uuid4(),
            secret=secret(token="x"),
            name=None,
            actor_id=lab.actor,
            trace_id=uuid.uuid4(),
        )


def test_ciphertext_is_bound_to_its_row_and_key_and_a_missing_key_disables_the_store(
    lab: SimpleNamespace,
) -> None:
    one = lab.store.create(
        name="a",
        kind="bearer",
        secret=secret(token="one"),
        source_id=None,
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    two = lab.store.create(
        name="b",
        kind="bearer",
        secret=secret(token="two"),
        source_id=None,
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    with psycopg.connect(lab.dsn) as c:
        c.execute(
            "UPDATE platform_integration.credentials SET nonce = t.nonce, ciphertext = t.ciphertext FROM platform_integration.credentials t WHERE t.id = %s AND platform_integration.credentials.id = %s",
            (two.id, one.id),
        )
    with pytest.raises(CredentialUnavailable):  # moved ciphertext fails authentication
        lab.store.resolve(one.id, "TEST")
    with pytest.raises(CapabilityConflict, match="credential_unreadable"):
        lab.store.reveal(one.id, actor_id=lab.actor, trace_id=uuid.uuid4())
    wrong = SourceCredentialStore(lab.dsn, SourceKey(uuid.uuid4(), os.urandom(32)))
    with pytest.raises(CredentialUnavailable):
        wrong.resolve(two.id, "TEST")
    disabled = SourceCredentialStore(lab.dsn, None)
    assert not disabled.enabled and not disabled.available(two.id)
    with pytest.raises(CapabilityUnavailable, match="source_credential_key_unavailable"):
        disabled.create(
            name="n",
            kind="bearer",
            secret=secret(token="t"),
            source_id=None,
            actor_id=lab.actor,
            trace_id=uuid.uuid4(),
        )
    with pytest.raises(CredentialUnavailable):
        disabled.resolve(two.id, "TEST")


def test_the_page_store_comes_first_and_the_operator_environment_still_works(
    lab: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    view = lab.store.create(
        name="a",
        kind="database_password",
        secret=secret(password="from-page"),
        source_id=None,
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    operator = uuid.uuid4()
    monkeypatch.setenv("ABP_TEST_OPERATOR_PASSWORD", "from-env")
    environment = EnvironmentCredentialResolver(
        {(operator, "TEST"): ("database_password", "ABP_TEST_OPERATOR_PASSWORD")}
    )
    resolver = CompositeCredentialResolver(lab.store, environment)
    assert (
        resolver.resolve(view.id, "TEST").database_password == "from-page"
        and resolver.resolve(operator, "TEST").database_password == "from-env"
    )
    with pytest.raises(CredentialUnavailable):
        resolver.resolve(uuid.uuid4(), "TEST")
    off = CompositeCredentialResolver(SourceCredentialStore(lab.dsn, None), environment)
    assert off.resolve(operator, "TEST").database_password == "from-env"
    for kind, value, expected in (
        ("api_key", "k1", CredentialMaterial(api_key="k1")),
        ("basic", "u:p", CredentialMaterial(basic_username="u", basic_password="p")),
    ):
        monkeypatch.setenv("ABP_TEST_ENV_KIND", value)
        ref = uuid.uuid4()
        assert (
            EnvironmentCredentialResolver({(ref, "TEST"): (kind, "ABP_TEST_ENV_KIND")}).resolve(
                ref, "TEST"
            )
            == expected
        )
    monkeypatch.setenv("ABP_TEST_ENV_KIND", "nocolon")
    with pytest.raises(CredentialUnavailable):
        EnvironmentCredentialResolver({(operator, "TEST"): ("basic", "ABP_TEST_ENV_KIND")}).resolve(
            operator, "TEST"
        )
    assert (
        CredentialSetting(id=operator, environment="TEST", kind="api_key", variable="ABP_X").kind
        == "api_key"
    )


def test_credential_references_list_page_credentials_with_the_operator_ones(
    lab: SimpleNamespace,
) -> None:
    view = lab.store.create(
        name="页面凭据",
        kind="bearer",
        secret=secret(token="t"),
        source_id=lab.source,
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    elsewhere = lab.store.create(
        name="别处",
        kind="bearer",
        secret=secret(token="t"),
        source_id=None,
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    operator = CredentialSetting(
        id=uuid.uuid4(), environment="TEST", kind="bearer", variable="ABP_OP", name="运维"
    )
    app = IntegrationApplication(
        Mock(),
        Mock(),
        credentials=IntegrationCredentialCatalog((operator,)),
        credential_store=lab.store,
    )
    app.authority = Mock()
    names = [r.name for r in app.credential_references("bearer", lab.source)]
    assert names == ["运维", "页面凭据", "别处"] and {
        r.id for r in app.credential_references("bearer", None)
    } >= {view.id, elsewhere.id}
    assert [r.name for r in app.credential_references("api_key", lab.source)] == []


# -- authority: manage permission, audit, headers ---------------------------------------------
def application(lab: SimpleNamespace, allowed: bool = True) -> IntegrationApplication:
    access = SimpleNamespace(current_subject=lambda: SimpleNamespace(id=lab.actor))
    registry = Mock()
    app = IntegrationApplication(
        access,
        registry,
        credential_store=lab.store,
        permit_store=NetworkPermitStore(lab.dsn, lambda host, port: ["127.0.0.1"]),
    )  # type: ignore[arg-type]
    app.authority = Mock()
    if not allowed:
        app.authority.require.side_effect = AccessDeniedError()
    return app


def test_reveal_needs_manage_permission_is_recorded_and_never_cached(lab: SimpleNamespace) -> None:
    allowed = application(lab)
    view = allowed.create_credential(
        name="a", kind="basic", secret=SECRETS["basic"], source_id=lab.source
    )
    allowed.authority.require.assert_called_with("update", "data_source", lab.source)
    denied = application(lab, allowed=False)
    with pytest.raises(AccessDeniedError):
        denied.reveal_credential(view.id)
    with pytest.raises(AccessDeniedError):
        denied.create_credential(name="b", kind="bearer", secret=SECRETS["bearer"], source_id=None)
    assert [e["action"] for e in lab.store.events(view.id)] == [
        "created"
    ]  # a denied reveal leaves no plaintext and no event
    revealed = allowed.reveal_credential(view.id)
    assert revealed.secret == {"username": "service", "password": "s3cret!"}
    assert [e["action"] for e in lab.store.events(view.id)] == ["created", "revealed"]
    holder = SimpleNamespace(app=allowed)
    response = reveal_credential(view.id, holder.app)
    assert (
        response.headers["cache-control"] == "no-store"
        and response.headers["pragma"] == "no-cache"
        and b"s3cret!" in response.body
    )
    assert len(lab.store.events(view.id)) == 3
    assert allowed.credential(view.id).masked["password"] == MASK
    allowed.authority.require.assert_called_with("read", "data_source", lab.source)
    updated = allowed.replace_credential(
        view.id, secret=secret(username="svc2", password="p2"), name=None
    )
    assert updated.revision == 2 and "p2" not in updated.model_dump_json()


def test_the_new_routes_are_registered_application_authorised_routes() -> None:
    sid, cid = uuid.uuid4(), uuid.uuid4()
    for method, path in (
        ("POST", "/v1/integration-credentials"),
        ("GET", "/v1/integration-credentials"),
        ("GET", f"/v1/integration-credentials/{cid}"),
        ("PUT", f"/v1/integration-credentials/{cid}"),
        ("POST", f"/v1/integration-credentials/{cid}/reveal"),
        ("PUT", f"/v1/data-sources/{sid}/network-permit"),
        ("GET", f"/v1/data-sources/{sid}/network-permits"),
        ("POST", f"/v1/data-sources/{sid}/network-permits/{cid}/resolve"),
    ):
        assert _route(method, path, b"").operation is None, (method, path)
    for method, path in (
        ("DELETE", f"/v1/integration-credentials/{cid}"),
        ("GET", f"/v1/integration-credentials/{cid}/reveal"),
        ("POST", f"/v1/integration-credentials/{cid}/other"),
    ):
        assert _route(method, path, b"").operation is not None, (method, path)


# -- permits ----------------------------------------------------------------------------------
def test_a_permit_is_pinned_re_resolved_audited_and_limited_to_safe_addresses(
    lab: SimpleNamespace,
) -> None:
    answers = {"db.internal": ["10.0.0.5", "10.0.0.6"]}
    store = NetworkPermitStore(lab.dsn, lambda host, port: answers.get(host, []))
    view = store.pin(
        lab.source,
        PermitInput(host="db.internal", port=3306, database="shop"),
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    assert (
        view.addresses == ("10.0.0.5", "10.0.0.6")
        and view.revision == 1
        and store.for_source(lab.source) == (view,)
    )
    answers["db.internal"] = ["10.0.0.9"]
    again = store.resolve_again(view.id, actor_id=lab.actor, trace_id=uuid.uuid4())
    assert (again.id, again.revision, again.addresses) == (view.id, 2, ("10.0.0.9",))
    same = store.pin(
        lab.source,
        PermitInput(host="db.internal", port=3306, database="shop"),
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    assert same.id == view.id and same.revision == 3 and len(store.all()) == 1
    other = store.pin(
        lab.source,
        PermitInput(host="db.internal", port=3306),
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    assert other.id != view.id and len(store.all()) == 2  # another database is another permit
    assert [e["action"] for e in store.events(view.id)] == [
        "pinned",
        "resolved_again",
        "resolved_again",
    ]
    for bad in (["0.0.0.0"], ["224.0.0.1"], ["169.254.169.254"], ["10.0.0.1", "169.254.1.1"]):
        answers["bad.example"] = bad
        with pytest.raises(CapabilityConflict, match="destination_unsafe"):
            store.pin(
                lab.source,
                PermitInput(host="bad.example", port=3306),
                actor_id=lab.actor,
                trace_id=uuid.uuid4(),
            )
    with pytest.raises(CapabilityConflict, match="host_not_resolved"):
        store.pin(
            lab.source,
            PermitInput(host="nowhere.example", port=3306),
            actor_id=lab.actor,
            trace_id=uuid.uuid4(),
        )
    with pytest.raises(ValidationError):
        PermitInput(host="bad host", port=3306)
    with pytest.raises(CapabilityNotFound):
        store.resolve_again(uuid.uuid4(), actor_id=lab.actor, trace_id=uuid.uuid4())
    with psycopg.connect(lab.dsn) as c, pytest.raises(psycopg.Error, match="immutable"):
        c.execute("DELETE FROM platform_integration.network_permit_events")


def test_stored_permits_join_the_operator_ones_in_the_runtime_check(lab: SimpleNamespace) -> None:
    store = NetworkPermitStore(lab.dsn, lambda host, port: ["10.0.0.5"])
    binding = MysqlBinding(
        id=uuid.uuid4(),
        revision=1,
        source_id=lab.source,
        host="db.internal",
        port=3306,
        database="shop",
        username="u",
        credential_ref=uuid.uuid4(),
        approved_addresses=("10.0.0.5",),
        table_name="t",
        columns=("a",),
    )
    registry = Mock()
    registry.resolve.return_value = binding
    operator = NetworkPermit(lab.source, "TEST", "other.internal", 3306, ("10.0.0.7",), "shop")
    factory = GovernedProviderFactory(
        registry,
        Mock(),
        permits=(operator,),
        protected_databases=("platform",),
        stored_permits=lambda: tuple(
            NetworkPermit(p.source_id, "TEST", p.host, p.port, p.addresses, p.database)
            for p in store.all()
        ),
    )
    ref = SimpleNamespace(source_id=lab.source, binding_id=binding.id, revision=1)
    with pytest.raises(CapabilityConflict, match="destination_not_approved"):
        factory.checked_binding(ref, "TEST")  # type: ignore[arg-type]
    store.pin(
        lab.source,
        PermitInput(host="db.internal", port=3306, database="shop"),
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    assert factory.checked_binding(ref, "TEST") is binding  # type: ignore[arg-type]
    wider = binding.model_copy(update={"approved_addresses": ("10.0.0.5", "10.0.0.99")})
    registry.resolve.return_value = wider
    with pytest.raises(CapabilityConflict, match="destination_not_approved"):
        factory.checked_binding(ref, "TEST")  # type: ignore[arg-type]
    assert len(factory.permits) == 2


def test_migration_0171_down_refuses_retained_rows(lab: SimpleNamespace) -> None:
    lab.store.create(
        name="a",
        kind="bearer",
        secret=secret(token="t"),
        source_id=None,
        actor_id=lab.actor,
        trace_id=uuid.uuid4(),
    )
    with psycopg.connect(lab.dsn) as c, pytest.raises(psycopg.Error, match="retained"):
        c.execute(DOWN171)
    with psycopg.connect(lab.dsn) as c:
        c.execute(
            "ALTER TABLE platform_integration.credential_events DISABLE TRIGGER credential_events_immutable"
        )
        c.execute("DELETE FROM platform_integration.credential_events")
        c.execute("DELETE FROM platform_integration.credentials")
        c.execute(DOWN171)
        c.execute(UP171)


# -- the key file -----------------------------------------------------------------------------
def test_the_key_file_is_its_own_checked_file_created_only_by_tooling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "secrets"
    path = directory / "source-credentials.key"
    created = source_key.create(path)
    assert (
        oct(path.stat().st_mode & 0o777) == "0o600"
        and oct(directory.stat().st_mode & 0o777) == "0o700"
    )
    assert source_key.read(path) == created and "REDACTED" in repr(created)
    with pytest.raises(FileExistsError):
        source_key.create(path)
    monkeypatch.setenv("PLATFORM_SOURCE_CREDENTIAL_KEY_FILE", str(path))
    assert source_key.discover() == path
    monkeypatch.setenv("PLATFORM_SOURCE_CREDENTIAL_KEY_FILE", str(directory / "missing.key"))
    assert source_key.discover() is None
    os.chmod(path, 0o644)
    with pytest.raises(SourceKeyError):
        source_key.read(path)
    os.chmod(path, 0o600)
    os.chmod(directory, 0o755)
    with pytest.raises(SourceKeyError):
        source_key.read(path)
    from agent_platform_api.browser import site_key
    from agent_platform_api.capability.composition import load_source_key

    assert (
        source_key.ENVIRONMENT_FILE != site_key.ENVIRONMENT_FILE
        and source_key.SCHEMA != site_key.SCHEMA
    )
    os.chmod(directory, 0o700)
    monkeypatch.setenv("PLATFORM_SOURCE_CREDENTIAL_KEY_FILE", str(path))
    assert load_source_key() == created
    path.write_text("{}")
    assert load_source_key() is None


UP173 = (ROOT / "migrations/platform/0173_source_credential_disable.up.sql").read_text()
DOWN173 = (ROOT / "migrations/platform/0173_source_credential_disable.down.sql").read_text()


def test_a_disabled_credential_resolves_for_nothing_and_is_neither_listed_nor_revealed(
    lab: SimpleNamespace,
) -> None:
    with psycopg.connect(lab.dsn) as c:
        c.execute(UP173)
    view = lab.store.create(
        name="待停用", kind="bearer", secret=SECRETS["bearer"], source_id=lab.source,
        actor_id=lab.actor, trace_id=uuid.uuid4(),
    )  # fmt: skip
    assert lab.store.available(view.id)
    lab.store.disable(view.id, actor_id=lab.actor, trace_id=uuid.uuid4())
    assert not lab.store.available(view.id)
    assert view.id not in {item.id for item in lab.store.by_kind(None)}
    with pytest.raises(CapabilityConflict, match="credential_disabled"):
        lab.store.reveal(view.id, actor_id=lab.actor, trace_id=uuid.uuid4())
    assert [e["action"] for e in lab.store.events(view.id)][-1] == "disabled"
    with psycopg.connect(lab.dsn) as c, pytest.raises(psycopg.errors.RaiseException):
        c.execute(DOWN173)
