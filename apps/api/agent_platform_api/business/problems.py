"""Structure-only modeling problems: paths, error types and platform rule text, never input."""

import re
from collections.abc import Sequence

from pydantic import Field, ValidationError

from .domain import Definition

_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-]{0,63}$")
_INPUT_ECHO = {"union_tag_invalid": "Tag does not match any allowed kind at this position"}


class ModelingProblem(Definition):
    path: str = Field(max_length=400)
    type: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=300)


def problem_path(loc: Sequence[object]) -> str:
    path = ""
    for part in loc[:24]:
        if isinstance(part, int) or (isinstance(part, str) and part.isdecimal()):
            path += f"[{part}]"
        else:
            name = part if isinstance(part, str) and _NAME.fullmatch(part) else "*"
            path += ("." if path else "") + name
    return path


def problem_message(kind: str, message: str) -> str:
    if kind in _INPUT_ECHO:
        return _INPUT_ECHO[kind]
    if kind.endswith("_parsing"):
        return "Input could not be parsed as the expected type"
    return (message or kind)[:300]


def validation_problems(error: ValidationError, limit: int = 20) -> tuple[ModelingProblem, ...]:
    return tuple(
        ModelingProblem(
            path=problem_path(item["loc"]),
            type=item["type"][:80] or "invalid",
            message=problem_message(item["type"], item["msg"]),
        )
        for item in error.errors(include_url=False, include_input=False, include_context=False)[
            :limit
        ]
    )
