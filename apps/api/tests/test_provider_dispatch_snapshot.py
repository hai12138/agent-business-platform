"""Non-secret private operator snapshots; no network, real approval or database."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_execution.snapshot import DispatchSelection, OperatorSnapshotReader


def write_selection(path: Path, connections: dict[UUID, UUID], turns: dict[UUID, UUID]) -> None:
    selection = DispatchSelection(
        project="synthetic_local",
        admitted_ids=tuple(set(connections.values()) | set(turns.values())),
        connections=connections,
        analyst_turns=turns,
    )
    payload = selection.model_dump(mode="json")
    value = {
        "selection": payload,
        "approval": {
            "action": "run_synthetic_provider_dispatch",
            "project": "synthetic_local",
            "approved_by": "synthetic fixture",
            "approval_reference": "synthetic only",
            "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
            "selection_hash": snapshot_hash(payload),
        },
    }
    path.write_text(json.dumps(value))
    path.chmod(0o600)
    path.parent.chmod(0o700)


def write_real_selection(
    path: Path,
    connections: dict[UUID, UUID],
    turns: dict[UUID, UUID],
    hashes: dict[UUID, str],
    *,
    project: str = "synthetic_local",
) -> None:
    selection = DispatchSelection(
        schema_version="provider-dispatch/2",
        project=project,
        transport="real_provider",
        admitted_ids=tuple(hashes),
        connections=connections,
        analyst_turns=turns,
        admission_hashes=hashes,
    )
    payload = selection.model_dump(mode="json")
    path.write_text(
        json.dumps(
            {
                "selection": payload,
                "approval": {
                    "action": "run_real_provider_dispatch",
                    "project": project,
                    "approved_by": "synthetic fixture",
                    "approval_reference": "no supplier access",
                    "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
                    "selection_hash": snapshot_hash(payload),
                },
            }
        )
    )
    path.chmod(0o600)
    path.parent.chmod(0o700)


def test_v2_real_snapshot_needs_explicit_reader_and_cannot_switch_modes(tmp_path: Path) -> None:
    path = tmp_path.resolve() / "dispatch.json"
    registry, admission = uuid4(), uuid4()
    write_real_selection(path, {registry: admission}, {}, {admission: "a" * 64})
    assert OperatorSnapshotReader(path, "synthetic_local").read() is None
    reader = OperatorSnapshotReader(path, "synthetic_local", transport="real_provider")
    value = reader.read()
    assert value is not None and value.selection.admission_hashes == {admission: "a" * 64}
    write_selection(path, {registry: admission}, {})
    assert reader.read() is None
    legacy = OperatorSnapshotReader(path, "synthetic_local").read()
    assert legacy is not None and "admission_hashes" not in legacy.selection.model_dump(mode="json")


@pytest.mark.parametrize("fault", ["version", "transport", "action", "missing", "extra", "empty"])
def test_real_snapshot_requires_exact_nonempty_admission_hash_set(
    tmp_path: Path, fault: str
) -> None:
    path = tmp_path.resolve() / "dispatch.json"
    admission = uuid4()
    write_real_selection(path, {uuid4(): admission}, {}, {admission: "a" * 64})
    value = json.loads(path.read_text())
    if fault == "version":
        value["selection"].pop("schema_version")
    elif fault == "transport":
        value["selection"].pop("transport")
    elif fault == "action":
        value["approval"]["action"] = "run_synthetic_provider_dispatch"
    elif fault == "missing":
        value["selection"].pop("admission_hashes")
    elif fault == "extra":
        value["selection"]["admission_hashes"][str(uuid4())] = "b" * 64
    else:
        value["selection"].update(admitted_ids=[], connections={}, admission_hashes={})
    value["approval"]["selection_hash"] = snapshot_hash(value["selection"])
    path.write_text(json.dumps(value))
    assert OperatorSnapshotReader(path, "synthetic_local", transport="real_provider").read() is None


def test_snapshot_atomic_replacement_and_removal_close_selection(tmp_path: Path) -> None:
    path = tmp_path.resolve() / "dispatch.json"
    reader = OperatorSnapshotReader(path, "synthetic_local")
    assert reader.read() is None
    registry, first, second = uuid4(), uuid4(), uuid4()
    write_selection(path, {registry: first}, {})
    value = reader.read()
    assert value is not None and value.selection.connections == {registry: first}
    replacement = path.with_name("replacement.json")
    write_selection(replacement, {registry: second}, {})
    replacement.replace(path)
    value = reader.read()
    assert value is not None and value.selection.connections == {registry: second}
    path.unlink()
    assert reader.read() is None


@pytest.mark.parametrize(
    "fault",
    [
        "hash",
        "project",
        "expiry",
        "duplicate",
        "mode",
        "directory",
        "symlink",
        "hardlink",
        "oversize",
        "unknown",
        "real",
    ],
)
def test_invalid_snapshot_fails_closed(tmp_path: Path, fault: str) -> None:
    path = tmp_path.resolve() / "dispatch.json"
    write_selection(path, {uuid4(): uuid4()}, {})
    reader = OperatorSnapshotReader(path, "synthetic_local")
    value = json.loads(path.read_text())
    if fault == "hash":
        value["approval"]["selection_hash"] = "0" * 64
    elif fault == "project":
        value["approval"]["project"] = "other"
    elif fault == "expiry":
        value["approval"]["expires_at"] = "2000-01-01T00:00:00Z"
    elif fault == "unknown":
        value["secret"] = "synthetic disallowed field"
    elif fault == "real":
        value["selection"]["transport"] = "real_provider"
    elif fault == "duplicate":
        path.write_text(
            path.read_text()[:-1] + ',"approval":' + json.dumps(value["approval"]) + "}"
        )
    elif fault == "mode":
        path.chmod(0o644)
    elif fault == "directory":
        path.parent.chmod(0o755)
    elif fault == "symlink":
        target = path.with_name("target.json")
        path.rename(target)
        path.symlink_to(target)
    elif fault == "hardlink":
        path.with_name("hardlink.json").hardlink_to(path)
    elif fault == "oversize":
        path.write_text(" " * 65537)
    if fault in {"hash", "project", "expiry", "unknown", "real"}:
        path.write_text(json.dumps(value))
    assert reader.read() is None


def test_snapshot_rejects_symlink_parent_and_unbounded_maps(tmp_path: Path) -> None:
    path = tmp_path.resolve() / "private" / "dispatch.json"
    path.parent.mkdir(mode=0o700)
    write_selection(path, {}, {})
    link = tmp_path.resolve() / "alias"
    link.symlink_to(path.parent)
    assert OperatorSnapshotReader(link / "dispatch.json", "synthetic_local").read() is None
    with pytest.raises(ValueError):
        DispatchSelection(
            project="synthetic_local",
            admitted_ids=(),
            connections={uuid4(): uuid4()},
            analyst_turns={},
        )
    with pytest.raises(ValueError):
        DispatchSelection(
            project="synthetic_local",
            admitted_ids=tuple(uuid4() for _ in range(101)),
            connections={},
            analyst_turns={},
        )


def test_default_app_lifespan_never_creates_provider_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from agent_platform_api.main import create_app
    from agent_platform_api.provider_execution import runtime

    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)

    def denied(*args: object, **kwargs: object) -> None:
        raise AssertionError("default must remain closed")

    monkeypatch.setattr(runtime, "ThreadPoolExecutor", denied)
    monkeypatch.setattr(OperatorSnapshotReader, "read", denied)
    app = create_app()

    async def run() -> None:
        async with app.router.lifespan_context(app):
            assert not hasattr(app.state, "provider_runtime")

    asyncio.run(run())


def test_default_production_asgi_lifespan_passes_security_middleware(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from starlette.types import Message, Scope

    from agent_platform_api.main import create_production_app

    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    app = create_production_app()
    messages: list[Message] = []
    incoming: list[Message] = [{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}]

    async def receive() -> Message:
        return incoming.pop(0)

    async def send(message: Message) -> None:
        messages.append(message)

    async def run() -> None:
        scope: Scope = {"type": "lifespan", "asgi": {"version": "3.0"}}
        await app(scope, receive, send)

    asyncio.run(run())
    assert [m["type"] for m in messages] == [
        "lifespan.startup.complete",
        "lifespan.shutdown.complete",
    ]
    assert not hasattr(app.state, "provider_runtime")
