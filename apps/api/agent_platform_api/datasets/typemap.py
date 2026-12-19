"""Source column types of a database as platform field types (text, integer, decimal, ...)."""

from __future__ import annotations

PG_TYPES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("smallint", "integer", "bigint", "smallserial", "serial", "bigserial"), "integer"),
    (("numeric", "decimal", "real", "double precision", "money"), "decimal"),
    (("boolean",), "boolean"),
    (("date",), "date"),
    (("timestamp",), "datetime"),
)
MYSQL_INTEGERS = ("tinyint", "smallint", "mediumint", "int", "integer", "bigint", "year")
MYSQL_DECIMALS = ("decimal", "numeric", "float", "double", "real")


def map_pg_type(pg_type: str) -> str:
    lowered = pg_type.lower()
    if lowered.endswith("]"):
        return "text"
    for names, mapped in PG_TYPES:
        if any(
            lowered == name or lowered.startswith(name + "(") or lowered.startswith(name + " ")
            for name in names
        ):
            return mapped
    return "text"


def map_mysql_type(column_type: str) -> str:
    """tinyint(1) and bit(1) are booleans; an unsigned bigint may exceed 64 bits, so it is a
    decimal; enum, set, json, time and the character and binary types are text."""
    lowered = column_type.lower().strip()
    base = lowered.split("(", 1)[0].split(" ", 1)[0]
    if lowered.startswith(("tinyint(1)", "bit(1)")):
        return "boolean"
    if base == "bigint" and "unsigned" in lowered:
        return "decimal"
    if base in MYSQL_INTEGERS:
        return "integer"
    if base in MYSQL_DECIMALS:
        return "decimal"
    if base == "date":
        return "date"
    if base in ("datetime", "timestamp"):
        return "datetime"
    return "text"


def map_source_type(dialect: str, source_type: str) -> str:
    return map_mysql_type(source_type) if dialect == "mysql" else map_pg_type(source_type)
