"""问数 models as routing targets: prompt descriptions and the automatic positive cases."""

from __future__ import annotations

from typing import Any
from uuid import UUID

MAX_AUTO_CASES_PER_MODEL = 5
MAX_QUESTION = 200


class RoutingTargets:
    def __init__(self, modeling: Any, publications: Any, facts: Any) -> None:
        self._modeling, self._publications, self._facts = modeling, publications, facts

    def _published(self, model_id: UUID) -> tuple[str, Any] | None:
        """(model name, content of the CURRENT published version), or None when not published."""
        published = self._publications.active(model_id)
        if published is None:
            return None
        version = self._modeling.service.version(model_id, published["version_id"])
        content = version.blueprint.data_qa
        if content is None:
            return None
        return str(self._modeling.service.get(model_id).blueprint.metadata.name), content

    def describe(self, models: tuple[UUID, ...]) -> list[dict[str, str]]:
        """Capability-like prompt entries; the model id stands in for the publication id."""
        found: list[dict[str, str]] = []
        for model_id in models:
            current = self._published(model_id)
            if current is None:
                continue
            name, content = current
            dimensions: list[str] = []
            for dataset in content.datasets:
                state = self._facts.dataset(dataset.dataset_id, dataset.revision)
                if state is None or state.definition is None:
                    continue
                dimensions += [
                    f.label for f in state.definition.fields if f.role == "dimension"
                ] + ([] if state.definition.time_field is None else ["时间"])
            parts = [
                "问数：按指标统计数据，不执行业务操作",
                "指标：" + "、".join(m.label for m in content.metrics),
                "维度：" + "、".join(dict.fromkeys(dimensions)),
            ]
            if content.synonyms:
                parts.append("同义词：" + "、".join(s.term for s in content.synonyms))
            found.append(
                {
                    "publication_id": str(model_id),
                    "name": name,
                    "kind": "data_qa",
                    "description": "；".join(parts)[:1000],
                    "business_name": name,
                }
            )
        return found

    def auto_cases(self, models: tuple[UUID, ...]) -> list[dict[str, str]]:
        """Positive example questions of each model's published version (no model call)."""
        cases: list[dict[str, str]] = []
        seen: set[str] = set()
        for model_id in models:
            current = self._published(model_id)
            if current is None:
                continue
            name, content = current
            taken = 0
            for example in content.examples:
                question = example.question.strip()
                if example.negative or not question or len(question) > MAX_QUESTION:
                    continue
                if question in seen or taken >= MAX_AUTO_CASES_PER_MODEL:
                    continue
                seen.add(question)
                taken += 1
                cases.append({"model_id": str(model_id), "model_name": name, "question": question})
        return cases
