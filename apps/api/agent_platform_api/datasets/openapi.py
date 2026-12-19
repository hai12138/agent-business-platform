"""Local structure extraction for REST datasets: no external call, nothing beyond names and types.

`describe_endpoint` reads one GET endpoint of an OpenAPI 3 JSON document (internal `$ref` only,
cycle-safe, depth-limited); `infer_sample` does the same from a pasted JSON response. Neither
keeps the document or any sample value."""

from __future__ import annotations

import json
import re
from typing import Any

from .domain import DOTTED_PATH, DatasetError

MAX_DOCUMENT_BYTES = 2_000_000
MAX_SAMPLE_BYTES = 1_000_000
MAX_PATHS = 500
MAX_REF_DEPTH = 20
MAX_FIELDS = 300
MAX_PATH_SEGMENTS = 10
MAX_LIST_DEPTH = 3
MAX_ENUM = 100
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")


def _invalid() -> DatasetError:
    return DatasetError("unsupported_api_document", 422)


class _Resolver:
    def __init__(self, document: dict[str, Any]) -> None:
        self.document = document

    def resolve(self, node: Any, stack: tuple[str, ...] = ()) -> tuple[Any, tuple[str, ...], bool]:
        """(resolved node, reference stack, cyclic). External references are refused."""
        while isinstance(node, dict) and "$ref" in node:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/components/"):
                raise _invalid()
            if ref in stack:
                return {}, stack, True
            if len(stack) >= MAX_REF_DEPTH:
                raise _invalid()
            stack = (*stack, ref)
            target: Any = self.document
            for part in ref[2:].split("/"):
                part = part.replace("~1", "/").replace("~0", "~")
                if not isinstance(target, dict) or part not in target:
                    raise _invalid()
                target = target[part]
            node = target
        return node, stack, False


def _leaf(schema: dict[str, Any]) -> tuple[str, list[str]]:
    kind, fmt = schema.get("type"), schema.get("format")
    values = schema.get("enum")
    if isinstance(values, list) and values and all(isinstance(v, str) for v in values):
        return "enum", [v[:80] for v in values[:MAX_ENUM]]
    if kind == "integer":
        return "integer", []
    if kind == "number":
        return "decimal", []
    if kind == "boolean":
        return "boolean", []
    if kind == "string" and fmt == "date":
        return "date", []
    if kind == "string" and fmt == "date-time":
        return "datetime", []
    return "text", []


class _Flattener:
    def __init__(self, resolver: _Resolver) -> None:
        self.resolver = resolver

    def properties(self, schema: Any, stack: tuple[str, ...]) -> dict[str, Any] | None:
        """Merged object properties (allOf merged, first oneOf/anyOf branch), or None."""
        node, stack, cyclic = self.resolver.resolve(schema, stack)
        if cyclic or not isinstance(node, dict):
            return None
        merged: dict[str, Any] = {}
        found = False
        for part in node.get("allOf", []) if isinstance(node.get("allOf"), list) else []:
            sub = self.properties(part, stack)
            if sub is not None:
                merged.update(sub)
                found = True
        for key in ("oneOf", "anyOf"):
            branches = node.get(key)
            if isinstance(branches, list) and branches:
                sub = self.properties(branches[0], stack)
                if sub is not None:
                    merged.update(sub)
                    found = True
        props = node.get("properties")
        if isinstance(props, dict):
            for name, value in props.items():
                merged[name] = (value, stack)
            found = True
        if found:
            return {k: v if isinstance(v, tuple) else (v, stack) for k, v in merged.items()}
        return None

    def flatten(
        self,
        schema: Any,
        stack: tuple[str, ...],
        prefix: str = "",
        out: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        out = [] if out is None else out
        props = self.properties(schema, stack)
        if props is None:
            return out
        for name, (child, child_stack) in props.items():
            if not isinstance(name, str) or len(out) >= MAX_FIELDS:
                continue
            path = f"{prefix}.{name}" if prefix else name
            if not DOTTED_PATH.fullmatch(path) or path.count(".") + 1 > MAX_PATH_SEGMENTS:
                continue
            node, node_stack, cyclic = self.resolver.resolve(child, child_stack)
            if cyclic or not isinstance(node, dict):
                continue
            if node.get("type") == "array":
                continue
            if (
                self.properties(node, node_stack) is not None
                and node.get("type", "object") == "object"
            ):
                self.flatten(node, node_stack, path, out)
                continue
            kind, values = _leaf(node)
            entry: dict[str, Any] = {"source_name": path, "type": kind}
            if values:
                entry["enum_values"] = values
            description = node.get("description")
            if isinstance(description, str) and description.strip():
                entry["description"] = description.strip()[:200]
            out.append(entry)
        return out

    def list_candidates(
        self, schema: Any, stack: tuple[str, ...] = (), prefix: str = "", depth: int = 0
    ) -> list[dict[str, Any]]:
        node, stack, cyclic = self.resolver.resolve(schema, stack)
        if cyclic or not isinstance(node, dict):
            return []
        if node.get("type") == "array":
            item, item_stack, item_cyclic = self.resolver.resolve(node.get("items", {}), stack)
            if item_cyclic or self.properties(item, item_stack) is None:
                return []
            fields = self.flatten(item, item_stack)
            return [{"list_path": prefix, "fields": fields}] if fields else []
        if depth >= MAX_LIST_DEPTH:
            return []
        props = self.properties(node, stack)
        result: list[dict[str, Any]] = []
        for name, (child, child_stack) in (props or {}).items():
            path = f"{prefix}.{name}" if prefix else str(name)
            if DOTTED_PATH.fullmatch(path):
                result.extend(self.list_candidates(child, child_stack, path, depth + 1))
        return result


_PURPOSES = (
    ("time_from", ("from", "start", "since", "begin", "after")),
    ("time_to", ("to", "end", "until", "before")),
    ("page_size", ("page_size", "pagesize", "per_page", "limit", "size")),
    ("page", ("page", "offset", "cursor", "page_no", "pageno")),
)


def _purpose(name: str, required: bool) -> str:
    lowered = re.sub(r"[^a-z_]", "", re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower())
    for purpose, hints in _PURPOSES:
        if any(
            lowered == hint or lowered.endswith("_" + hint) or lowered.startswith(hint + "_")
            for hint in hints
        ):
            return purpose
    return "other" if required else "filter"


def _parameters(resolver: _Resolver, *groups: Any) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for group in groups:
        if not isinstance(group, list):
            continue
        for raw in group:
            item, _stack, cyclic = resolver.resolve(raw)
            if cyclic or not isinstance(item, dict) or item.get("in") != "query":
                continue
            name = item.get("name")
            if not isinstance(name, str) or not name or len(name) > 100:
                continue
            required = item.get("required") is True
            found[name] = {
                "name": name,
                "in": "query",
                "required": required,
                "purpose": _purpose(name, required),
            }
    return list(found.values())[:50]


def _rewrite_refs(node: Any) -> Any:
    if isinstance(node, dict):
        return {
            key: (
                value.replace("#/definitions/", "#/components/schemas/").replace(
                    "#/parameters/", "#/components/parameters/"
                )
                if key == "$ref" and isinstance(value, str)
                else _rewrite_refs(value)
            )
            for key, value in node.items()
        }
    if isinstance(node, list):
        return [_rewrite_refs(item) for item in node]
    return node


def _convert_parameter(parameter: Any) -> Any:
    if not isinstance(parameter, dict) or "$ref" in parameter:
        return parameter
    if parameter.get("in") == "body":
        return {**parameter, "in": "body"}
    converted = {
        k: v for k, v in parameter.items() if k in ("name", "in", "required", "description")
    }
    converted["schema"] = {
        k: v for k, v in parameter.items() if k in ("type", "format", "enum", "items", "default")
    }
    return converted


def normalize_document(document: dict[str, Any]) -> dict[str, Any]:
    """A Swagger 2 document as the OpenAPI 3 shape the rest of this module reads (servers from
    host / basePath / schemes, parameters, response schemas, definitions); OpenAPI 3 stays."""
    if not str(document.get("swagger", "")).startswith("2."):
        return document
    document = _rewrite_refs(document)
    host = document.get("host")
    schemes = [s for s in document.get("schemes") or ["https"] if s in ("http", "https")]
    base = str(document.get("basePath") or "").rstrip("/")
    servers = [{"url": f"{scheme}://{host}{base}"} for scheme in schemes] if host else []
    paths: dict[str, Any] = {}
    for path, item in (document.get("paths") or {}).items():
        if not isinstance(item, dict):
            paths[path] = item
            continue
        converted: dict[str, Any] = {}
        for key, value in item.items():
            if key == "parameters" and isinstance(value, list):
                converted[key] = [_convert_parameter(p) for p in value]
            elif isinstance(value, dict) and key in ("get", "post", "put", "patch", "delete"):
                operation = dict(value)
                if isinstance(operation.get("parameters"), list):
                    operation["parameters"] = [
                        _convert_parameter(p) for p in operation["parameters"]
                    ]
                responses = {}
                for code, response in (operation.get("responses") or {}).items():
                    if isinstance(response, dict) and "schema" in response:
                        response = {
                            **{k: v for k, v in response.items() if k != "schema"},
                            "content": {"application/json": {"schema": response["schema"]}},
                        }
                    responses[code] = response
                operation["responses"] = responses
                converted[key] = operation
            else:
                converted[key] = value
        paths[path] = converted
    return {
        "openapi": "3.0.0",
        "info": document.get("info", {}),
        "servers": servers,
        "paths": paths,
        "components": {
            "schemas": document.get("definitions", {}),
            "parameters": {
                k: _convert_parameter(v) for k, v in (document.get("parameters") or {}).items()
            },
        },
    }


def _checked_document(document: dict[str, Any]) -> dict[str, Any]:
    try:
        encoded = json.dumps(document, allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError):
        raise _invalid() from None
    paths = document.get("paths")
    if (
        len(encoded) > MAX_DOCUMENT_BYTES
        or not str(document.get("openapi", "")).startswith("3.")
        or not isinstance(paths, dict)
        or not paths
        or len(paths) > MAX_PATHS
    ):
        raise _invalid()
    return paths


def list_get_endpoints(document: dict[str, Any]) -> list[dict[str, str]]:
    document = normalize_document(document)
    paths = _checked_document(document)
    result = []
    for path, item in sorted(paths.items()):
        operation = item.get("get") if isinstance(item, dict) else None
        if isinstance(path, str) and path.startswith("/") and isinstance(operation, dict):
            summary = operation.get("summary") or operation.get("operationId") or ""
            result.append({"path": path, "summary": str(summary)[:200]})
    return result


def describe_endpoint(document: dict[str, Any], path: str | None = None) -> dict[str, Any]:
    """Snapshot content for one GET endpoint (the first GET endpoint when `path` is omitted)."""
    document = normalize_document(document)
    paths = _checked_document(document)
    endpoints = list_get_endpoints(document)
    chosen = path if path is not None else (endpoints[0]["path"] if endpoints else None)
    if chosen is None or chosen not in paths or not any(e["path"] == chosen for e in endpoints):
        raise DatasetError("endpoint_not_found", 422)
    resolver = _Resolver(document)
    item, _stack, cyclic = resolver.resolve(paths[chosen])
    if cyclic or not isinstance(item, dict) or not isinstance(item.get("get"), dict):
        raise _invalid()
    operation = item["get"]
    responses = operation.get("responses")
    response = responses.get("200") if isinstance(responses, dict) else None
    response, _stack, cyclic = resolver.resolve(response)
    content = response.get("content") if isinstance(response, dict) else None
    media = content.get("application/json") if isinstance(content, dict) else None
    schema = media.get("schema") if isinstance(media, dict) else None
    if schema is None or cyclic:
        raise DatasetError("no_json_response", 422)
    servers = [
        str(s["url"]) for s in document.get("servers") or [] if isinstance(s, dict) and s.get("url")
    ]
    return {
        **({"servers": servers[:5]} if servers else {}),
        "endpoint": {"method": "GET", "path": chosen},
        "params": _parameters(resolver, item.get("parameters"), operation.get("parameters")),
        "list_candidates": _Flattener(resolver).list_candidates(schema),
    }


def _sample_type(values: list[Any]) -> str:
    kinds = {
        "boolean"
        if isinstance(v, bool)
        else "integer"
        if isinstance(v, int)
        else "decimal"
        if isinstance(v, float)
        else "datetime"
        if isinstance(v, str) and _DATETIME.match(v)
        else "date"
        if isinstance(v, str) and _DATE.match(v)
        else "text"
        for v in values
        if v is not None
    }
    if not kinds:
        return "text"
    if kinds == {"integer", "decimal"}:
        return "decimal"
    return next(iter(kinds)) if len(kinds) == 1 else "text"


def _sample_fields(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    columns: dict[str, list[Any]] = {}

    def walk(node: dict[str, Any], prefix: str, depth: int) -> None:
        for key, value in node.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if (
                not DOTTED_PATH.fullmatch(path)
                or depth >= MAX_PATH_SEGMENTS
                or len(columns) >= MAX_FIELDS
            ):
                continue
            if isinstance(value, dict):
                walk(value, path, depth + 1)
            elif not isinstance(value, list):
                columns.setdefault(path, []).append(value)

    for item in items[:20]:
        walk(item, "", 0)
    return [{"source_name": name, "type": _sample_type(values)} for name, values in columns.items()]


def _sample_candidates(value: Any, prefix: str = "", depth: int = 0) -> list[dict[str, Any]]:
    if isinstance(value, list):
        items = [v for v in value if isinstance(v, dict)]
        fields = _sample_fields(items) if items else []
        return [{"list_path": prefix, "fields": fields}] if fields else []
    if not isinstance(value, dict) or depth >= MAX_LIST_DEPTH:
        return []
    result: list[dict[str, Any]] = []
    for key, child in value.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if DOTTED_PATH.fullmatch(path):
            result.extend(_sample_candidates(child, path, depth + 1))
    return result


def infer_sample(sample: Any) -> dict[str, Any]:
    try:
        size = len(json.dumps(sample, allow_nan=False).encode())
    except (TypeError, ValueError, RecursionError):
        raise DatasetError("unsupported_sample", 422) from None
    if size > MAX_SAMPLE_BYTES:
        raise DatasetError("unsupported_sample", 422)
    candidates = _sample_candidates(sample)
    if not candidates:
        raise DatasetError("no_list_found", 422)
    return {"params": [], "list_candidates": candidates}
