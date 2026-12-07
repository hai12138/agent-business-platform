"""Composition of live 问数: one runner, guard and result cache per application."""

from __future__ import annotations

from typing import Any

from agent_platform_api.analytics.config import writer_dsn
from agent_platform_api.capability.contracts import ProviderReference

from .domain import DataQaModel
from .live import LiveDataset, LiveRunner
from .live_guard import SourceGuard
from .result_cache import ResultCache


def live_kwargs(state: Any) -> dict[str, Any]:
    """`DataQaApplication` keyword arguments for live datasets and the result cache."""
    cache = getattr(state, "dataqa_cache", None)
    if cache is None:
        cache = state.dataqa_cache = ResultCache()
    runner = getattr(state, "dataqa_live", None)
    writer = writer_dsn()
    if runner is None and writer:
        runner = state.dataqa_live = LiveRunner(writer, SourceGuard())
    services = getattr(state, "capability_services", None)
    datasets = getattr(state, "dataset_repository", None)
    sync = getattr(state, "dataset_sync_repository", None)
    process = getattr(state, "process_analytics", None)
    if runner is None or services is None or datasets is None:
        return {"cache": cache, "process": process}

    def resolve(model: DataQaModel) -> dict[str, LiveDataset]:
        found: dict[str, LiveDataset] = {}
        for item in model.datasets:
            revision = next(
                (r for r in datasets.revisions(item.dataset_id) if r.revision == item.revision),
                None,
            )
            if revision is None or revision.definition.fetch_mode != "live":
                continue
            dataset = datasets.get(item.dataset_id)
            reference = ProviderReference(
                source_id=dataset.source_id,
                binding_id=dataset.binding_id,
                revision=dataset.binding_revision,
            )
            reader = (
                services.providers.rest_row_reader(reference)
                if dataset.kind == "rest_endpoint"
                else services.providers.row_reader(reference)
            )
            page_size = 100
            if dataset.kind == "rest_endpoint":
                config = sync.config(item.dataset_id) if sync is not None else None
                reader.bucket.rate = float((config or {}).get("requests_per_second") or 2)
                page_size = int((config or {}).get("page_size") or 100)
            found[item.alias] = LiveDataset(
                item.alias, dataset, revision.definition, reader, page_size
            )
        return found

    return {"cache": cache, "live": runner, "live_datasets": resolve, "process": process}
