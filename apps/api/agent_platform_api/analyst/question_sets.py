"""Bounded provider question metadata; not connected to generation or persistence."""

from collections.abc import Sequence
from typing import Annotated, Any, Literal, Self

from pydantic import ConfigDict, Field, field_validator, model_validator

from agent_platform_api.business.domain import Definition

QuestionId = Annotated[str, Field(strict=True, min_length=1, max_length=64, pattern=r"[^\s]")]
DescriptionText = Annotated[str, Field(strict=True, max_length=500)]


def _omit_default(schema: dict[str, Any]) -> None:
    schema.pop("default", None)


class _ExactTextDefinition(Definition):
    # Preserve evidence text. Compare with the validated legacy questions explicitly;
    # trimming this new metadata would silently change its canonical representation.
    model_config = ConfigDict(str_strip_whitespace=False)


class QuestionOption(_ExactTextDefinition):
    id: QuestionId
    label: str = Field(strict=True, min_length=1, max_length=160, pattern=r"[^\s]")
    description: DescriptionText | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        json_schema_extra=_omit_default,
    )

    @field_validator("description", mode="before", json_schema_input_type=DescriptionText)
    @classmethod
    def supplied_description_is_text(cls, value: object) -> object:
        if value is None:
            raise ValueError("analyst_question_description_invalid")
        return value


class QuestionItem(_ExactTextDefinition):
    id: QuestionId
    question: str = Field(strict=True, min_length=1, max_length=1000, pattern=r"[^\s]")
    options: tuple[QuestionOption, ...] = Field(
        max_length=5, json_schema_extra={"anyOf": [{"maxItems": 0}, {"minItems": 2}]}
    )

    @model_validator(mode="after")
    def valid_options(self) -> Self:
        if len(self.options) == 1:
            raise ValueError("analyst_question_option_count")
        if len({option.id for option in self.options}) != len(self.options):
            raise ValueError("analyst_question_option_id_duplicate")
        if len({option.label for option in self.options}) != len(self.options):
            raise ValueError("analyst_question_option_label_duplicate")
        return self


class QuestionSet(_ExactTextDefinition):
    schema_version: Literal["analyst-question-set/1"]
    items: tuple[QuestionItem, ...] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def unique_questions(self) -> Self:
        if len({item.id for item in self.items}) != len(self.items):
            raise ValueError("analyst_question_id_duplicate")
        return self

    def require_questions(self, questions: Sequence[str]) -> Self:
        """Require the original validated Questions projection without rewriting it."""
        if tuple(item.question for item in self.items) != tuple(questions):
            raise ValueError("analyst_question_projection_mismatch")
        return self
