"""Draft suggestions from a structure read: time field, enum values and classification by name.

Pure and dialect-neutral. The structure has `columns: [{name, type (platform type), comment,
enum_values?, stats?}]`; suggestions are defaults of the draft and are flagged so a person reviews
them before the dataset is analysed (the analysis sends public statistics to a model)."""

# ruff: noqa: E501
from __future__ import annotations

import re
from typing import Any

MAX_ENUM_VALUES = 20
RESTRICTED = re.compile(r"id_?card|idcard|identity|identification|passport|身份证|证件|护照", re.I)
SENSITIVE = re.compile(
    r"phone|mobile|(^|[_\s])tel([_\s]|$)|telephone|手机|电话|email|e_mail|邮箱|address|地址|bank|iban|银行卡|(^|_)card_?no",
    re.I,
)
TIME_NAME = re.compile(r"(date|time|_at|日期|时间)$|^(date|time)_|日期|时间", re.I)
BUSINESS_TIME = re.compile(
    r"order|biz|business|trade|txn|transaction|pay|occur|下单|业务|交易|订单|发生", re.I
)
CREATED_TIME = re.compile(r"creat|date|日期|创建|新增", re.I)
MAINTENANCE_TIME = re.compile(r"updat|modif|delete|sync|load|etl|version|更新|修改|删除|同步", re.I)


def classification_of(name: str, comment: str = "") -> str | None:
    text = f"{name} {comment}"
    if RESTRICTED.search(text):
        return "Restricted"
    if SENSITIVE.search(text):
        return "Sensitive"
    return None


def time_field_of(columns: list[dict[str, Any]]) -> str | None:
    """The date or datetime column that dates a row: business dates before created, never updated."""
    best: tuple[int, str] | None = None
    for column in columns:
        if column["type"] not in ("date", "datetime"):
            continue
        name = f"{column['name']} {column.get('comment') or ''}"
        if MAINTENANCE_TIME.search(name):
            score = 0
        elif BUSINESS_TIME.search(name):
            score = 3
        elif CREATED_TIME.search(name):
            score = 2
        elif TIME_NAME.search(name):
            score = 1
        else:
            score = 0
        if score and (best is None or score > best[0]):
            best = (score, column["name"])
    return best[1] if best else None


def enum_values_of(column: dict[str, Any]) -> list[str]:
    """Values of a database enum, or of a low-cardinality text column whose statistics list them all."""
    declared = [str(v) for v in column.get("enum_values") or () if str(v)]
    if declared:
        return [v for v in declared if len(v) <= 80][:100]
    stats = column.get("stats") or {}
    distinct, common = stats.get("distinct"), stats.get("common_values") or []
    if (
        column["type"] == "text"
        and distinct is not None
        and 0 < distinct <= MAX_ENUM_VALUES
        and len(common) >= distinct
    ):
        values = [str(v) for v in common][:MAX_ENUM_VALUES]
        if all(0 < len(v) <= 80 for v in values) and len(set(values)) == len(values):
            return values
    return []


def suggest_fields(
    structure: dict[str, Any], mapped: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """`mapped` are the plain fields (source_name, label, type); returns them with suggestions and
    the draft-level patch (primary key, time field and grain)."""
    by_name = {c["name"]: c for c in structure["columns"]}
    typed = [
        {
            "name": f["source_name"],
            "type": f["type"],
            "comment": by_name[f["source_name"]].get("comment", ""),
        }
        for f in mapped
    ]
    fields: list[dict[str, Any]] = []
    for field in mapped:
        column = by_name[field["source_name"]]
        item = dict(field)
        level = classification_of(column["name"], column.get("comment") or "")
        if level is not None:
            item["classification"] = level
            item["classification_suggested"] = True
        elif values := enum_values_of(
            {**column, "type": field["type"] if field["type"] != "enum" else "text"}
        ):
            item["type"] = "enum"
            item["enum_values"] = values
        fields.append(item)
    patch: dict[str, Any] = {}
    if structure.get("primary_key"):
        patch["primary_key"] = structure["primary_key"]
    time_field = time_field_of(typed)
    if time_field:
        patch["time_field"] = time_field
        patch["grain"] = "day"
    return fields, patch
