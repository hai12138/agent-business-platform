"""Reply schema of the dataqa-model execution profile (choose a selection, or draft proposal)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DataQaModelOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_name: Literal["query_data_qa"] | None = None
    arguments: dict[str, Any] | None = None
    text: str = Field(default="", max_length=2000)
    proposal: dict[str, Any] | None = None
