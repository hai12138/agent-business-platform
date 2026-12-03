"""Reply schema of the dataset-analysis execution profile: one JSON proposal object."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DatasetAnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal: dict[str, Any] | None = None
    text: str = Field(default="", max_length=2000)
