"""Sync configuration, runs and storage consent: current-actor authority and gates."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.capability.management import ManagementAuthorization

from .domain import DatasetError
from .repository import PostgresDatasetRepository
from .sync_repository import PostgresSyncRepository

MIN_INTERVAL_SECONDS = 60
CURSOR_TYPES = ("integer", "decimal", "date", "datetime")


class SyncConfigInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_revision: int | None = Field(default=None, ge=1)
    mode: Literal["full", "incremental"]
    cursor_field: str | None = Field(default=None, max_length=200)
    lookback_seconds: int = Field(default=0, ge=0, le=86400)
    interval_seconds: int = Field(ge=MIN_INTERVAL_SECONDS)
    retention_mode: Literal["forever", "days"] = "forever"
    retention_days: int | None = Field(default=None, ge=1, le=36500)
    weekly_reconcile: bool = False
    page_size: int | None = Field(default=None, ge=1, le=1000)
    requests_per_second: float | None = Field(default=None, ge=0.1, le=10)


class ConsentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allowed: bool
    note: str = Field(default="", max_length=500)


class SyncApplication:
    def __init__(
        self,
        access: AccessApplication,
        datasets: PostgresDatasetRepository,
        sync: PostgresSyncRepository,
    ) -> None:
        self.access, self.datasets, self.sync = access, datasets, sync
        self.authority = ManagementAuthorization(access)

    def _actor(self) -> UUID:
        return self.access.current_subject().id

    # -- consent ----------------------------------------------------------------------------
    def consent(self, source_id: UUID) -> dict[str, Any]:
        self.authority.require("read", "data_source", source_id)
        found = self.sync.consent(source_id)
        return found or {
            "source_id": source_id,
            "allowed": False,
            "set_by": None,
            "set_at": None,
            "note": "",
        }

    def set_consent(self, source_id: UUID, body: ConsentInput) -> dict[str, Any]:
        self.authority.require("update", "data_source", source_id)
        return self.sync.set_consent(source_id, body.allowed, body.note, self._actor())

    # -- config -----------------------------------------------------------------------------
    def _dataset(self, dataset_id: UUID, action: str) -> Any:
        self.authority.require(action, "dataset", dataset_id)
        return self.datasets.get(dataset_id)

    def overview(self, dataset_id: UUID) -> dict[str, Any]:
        self._dataset(dataset_id, "read")
        return {"config": self.sync.config(dataset_id), "runs": self.sync.runs(dataset_id, 10)}

    def runs(self, dataset_id: UUID, limit: int, offset: int) -> list[dict[str, Any]]:
        self._dataset(dataset_id, "read")
        if not 1 <= limit <= 100 or offset < 0:
            raise DatasetError("invalid_page", 422)
        return self.sync.runs(dataset_id, limit, offset)

    def save_config(self, dataset_id: UUID, body: SyncConfigInput) -> dict[str, Any]:
        dataset = self._dataset(dataset_id, "sync")
        rest = dataset.kind == "rest_endpoint"
        consent = self.sync.consent(dataset.source_id)
        if not consent or not consent["allowed"]:
            raise DatasetError("storage_consent_required", 409)
        revision = body.dataset_revision or dataset.current_revision
        stored = next(
            (r for r in self.datasets.revisions(dataset_id) if r.revision == revision), None
        )
        if stored is None or stored.state != "confirmed":
            raise DatasetError("confirmed_revision_required", 422)
        definition = stored.definition
        if definition.fetch_mode != "synced":
            raise DatasetError("dataset_not_synced_type", 422)
        fields = {f.source_name: f.type for f in definition.fields}
        if rest and definition.rest is None:
            raise DatasetError("rest_description_required", 422)
        if not rest and (body.page_size is not None or body.requests_per_second is not None):
            raise DatasetError("rest_settings_not_applicable", 422)
        if body.mode == "incremental":
            allowed = ("date", "datetime") if rest else CURSOR_TYPES
            if body.cursor_field is None or fields.get(body.cursor_field) not in allowed:
                raise DatasetError("cursor_field_invalid", 422)
            if rest and not any(p.purpose == "time_from" for p in definition.rest.params):  # type: ignore[union-attr]
                raise DatasetError("time_from_param_required", 422)
            if not definition.primary_key:
                raise DatasetError("primary_key_required", 422)
        elif body.cursor_field is not None or body.lookback_seconds:
            raise DatasetError("cursor_requires_incremental", 422)
        if (body.retention_mode == "days") != (body.retention_days is not None):
            raise DatasetError("retention_days_mismatch", 422)
        if body.weekly_reconcile and not definition.primary_key:
            raise DatasetError("primary_key_required", 422)
        values = body.model_dump()
        values["dataset_revision"] = revision
        return self.sync.save_config(dataset_id, values, self._actor())

    def run_now(self, dataset_id: UUID) -> dict[str, Any]:
        dataset = self._dataset(dataset_id, "sync")
        config = self.sync.config(dataset_id)
        if config is None:
            raise DatasetError("sync_not_configured", 409)
        if config["state"] == "blocked":
            raise DatasetError("sync_blocked", 409)
        consent = self.sync.consent(dataset.source_id)
        if not consent or not consent["allowed"]:
            raise DatasetError("storage_consent_required", 409)
        return self.sync.enqueue(dataset_id, dataset.source_id, "manual", self._actor())

    def reconcile_now(self, dataset_id: UUID) -> dict[str, Any]:
        dataset = self._dataset(dataset_id, "sync")
        config = self.sync.config(dataset_id)
        if config is None:
            raise DatasetError("sync_not_configured", 409)
        if config["state"] == "blocked":
            raise DatasetError("sync_blocked", 409)
        consent = self.sync.consent(dataset.source_id)
        if not consent or not consent["allowed"]:
            raise DatasetError("storage_consent_required", 409)
        revision = next(
            r
            for r in self.datasets.revisions(dataset_id)
            if r.revision == config["dataset_revision"]
        )
        if not revision.definition.primary_key:
            raise DatasetError("primary_key_required", 422)
        return self.sync.enqueue(dataset_id, dataset.source_id, "reconcile", self._actor())

    def pause(self, dataset_id: UUID) -> dict[str, Any]:
        self._dataset(dataset_id, "sync")
        if self.sync.config(dataset_id) is None:
            raise DatasetError("sync_not_configured", 409)
        self.sync.set_state(dataset_id, "paused", "paused_by_user", self._actor())
        return self.overview(dataset_id)

    def resume(self, dataset_id: UUID) -> dict[str, Any]:
        dataset = self._dataset(dataset_id, "sync")
        if self.sync.config(dataset_id) is None:
            raise DatasetError("sync_not_configured", 409)
        consent = self.sync.consent(dataset.source_id)
        if not consent or not consent["allowed"]:
            raise DatasetError("storage_consent_required", 409)
        self.sync.set_state(dataset_id, "active", None, self._actor())
        return self.overview(dataset_id)
