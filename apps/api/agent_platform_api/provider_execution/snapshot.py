"""Private non-secret operator selection. File presence never grants database authority."""

import json
import os
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash

from .domain import Digest

TransportMode = Literal["synthetic_transport", "real_provider"]


class DispatchSelection(Definition):
    schema_version: Literal["provider-dispatch/1", "provider-dispatch/2"] = "provider-dispatch/1"
    project: str = Field(pattern=r"^[a-z][a-z0-9_-]{2,63}$")
    environment: Literal["TEST"] = "TEST"
    transport: TransportMode = "synthetic_transport"
    admitted_ids: tuple[UUID, ...] = Field(max_length=100)
    connections: dict[UUID, UUID] = Field(max_length=100)
    analyst_turns: dict[UUID, UUID] = Field(max_length=100)
    admission_hashes: dict[UUID, Digest] | None = Field(
        default=None, max_length=100, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def exact_set(self) -> Self:
        values = set(self.connections.values()) | set(self.analyst_turns.values())
        if len(set(self.admitted_ids)) != len(self.admitted_ids) or values != set(
            self.admitted_ids
        ):
            raise ValueError("provider_selection_invalid")
        if self.transport == "synthetic_transport":
            if self.schema_version != "provider-dispatch/1" or self.admission_hashes is not None:
                raise ValueError("provider_selection_invalid")
        elif (
            self.schema_version != "provider-dispatch/2"
            or not self.admitted_ids
            or self.admission_hashes is None
            or set(self.admission_hashes) != set(self.admitted_ids)
        ):
            raise ValueError("provider_real_selection_incomplete")
        return self


class DispatchApproval(Definition):
    action: Literal["run_synthetic_provider_dispatch", "run_real_provider_dispatch"]
    project: str
    approved_by: str = Field(min_length=1, max_length=200)
    approval_reference: str = Field(min_length=1, max_length=500)
    expires_at: AwareDatetime
    selection_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class DispatchSnapshot(Definition):
    selection: DispatchSelection
    approval: DispatchApproval

    @model_validator(mode="after")
    def exact_approval(self) -> Self:
        if (
            self.selection.project != self.approval.project
            or snapshot_hash(self.selection.model_dump(mode="json")) != self.approval.selection_hash
            or not self.approval.approved_by.strip()
            or not self.approval.approval_reference.strip()
            or self.approval.action
            != (
                "run_real_provider_dispatch"
                if self.selection.transport == "real_provider"
                else "run_synthetic_provider_dispatch"
            )
        ):
            raise ValueError("provider_snapshot_invalid")
        return self


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("provider_snapshot_invalid")
        result[key] = value
    return result


class OperatorSnapshotReader:
    """Explicit fixed path; bounded fd read, no symlinks, private owned directory and file.

    An operator-controlled record binds exact content, project/action and expiry. It is
    not cryptographic approval, an HTTP API, a secret file or a permission grant.
    Atomic rename updates selection without restarting the process-memory store.
    """

    def __init__(
        self, path: Path, project: str, *, transport: TransportMode = "synthetic_transport"
    ) -> None:
        if (
            not path.is_absolute()
            or ".." in path.parts
            or not project
            or transport not in ("synthetic_transport", "real_provider")
        ):
            raise ValueError("provider_snapshot_configuration")
        self.path, self.project = path, project
        self.transport = transport

    def read(self) -> DispatchSnapshot | None:
        descriptor: int | None = None
        directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        try:
            for part in self.path.parent.parts[1:]:
                next_directory = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
                )
                os.close(directory)
                directory = next_directory
            info = os.fstat(directory)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                return None
            descriptor = os.open(
                self.path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
            )
            info = os.fstat(descriptor)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_nlink != 1
                or info.st_size > 65536
            ):
                return None
            data = bytearray()
            while len(data) <= 65536:
                chunk = os.read(descriptor, 65537 - len(data))
                if not chunk:
                    break
                data.extend(chunk)
            after = os.fstat(descriptor)

            def stable(item: os.stat_result) -> tuple[int, ...]:
                return (
                    item.st_dev,
                    item.st_ino,
                    item.st_size,
                    item.st_mtime_ns,
                    item.st_ctime_ns,
                    item.st_mode,
                    item.st_uid,
                    item.st_nlink,
                )

            if len(data) > 65536 or stable(after) != stable(info):
                return None
            value = DispatchSnapshot.model_validate(json.loads(data, object_pairs_hook=_unique))
            if (
                value.selection.project != self.project
                or value.selection.transport != self.transport
                or value.approval.expires_at <= datetime.now(UTC)
            ):
                return None
            return value
        except (OSError, ValueError):
            return None
        finally:
            if descriptor is not None:
                os.close(descriptor)
            os.close(directory)
