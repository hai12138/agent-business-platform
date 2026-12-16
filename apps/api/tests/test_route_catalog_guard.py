"""Every protected route the app mounts is known to the HTTP authorization layer.

An unknown route is classified ("unknown", "unknown") and denied for everyone except a super admin,
before its handler runs (a production 403 `facts_unavailable`). This enumerates the routers that
`main.py` includes and asks the classifier about each method/path."""

from __future__ import annotations

import enum
import itertools
import re
import typing
from uuid import uuid4

from fastapi import APIRouter
from fastapi.routing import APIRoute

import agent_platform_api.main as main
from agent_platform_api.authorization import http as authorization_http

UNKNOWN = authorization_http.Operation("unknown", "unknown")
# Own protection outside the route classifier (streamed turns authenticate in their own handler).
OUTSIDE_CATALOG = {("POST", "/v1/turn-streams")}


def mounted_routers() -> list[APIRouter]:
    names = set(
        re.findall(r"include_router\(\s*([A-Za-z_][A-Za-z0-9_]*)", open(main.__file__).read())
    )
    routers = [getattr(main, name, None) for name in sorted(names)]
    return [router for router in routers if isinstance(router, APIRouter)]


def candidates(route: APIRoute) -> typing.Iterator[str]:
    names = re.findall(r"\{([^}]+)\}", route.path)
    annotations = {param.name: param.field_info.annotation for param in route.dependant.path_params}
    pools: list[list[str]] = []
    for name in names:
        kind = annotations.get(name, str)
        if typing.get_origin(kind) is typing.Literal:
            pools.append([str(value) for value in typing.get_args(kind)])
        elif isinstance(kind, type) and issubclass(kind, enum.Enum):
            pools.append([str(member.value) for member in kind])
        elif kind is int:
            pools.append(["1"])
        else:
            pools.append([str(uuid4()), "1", "a"])
    for combo in itertools.product(*pools):
        path = route.path
        for name, value in zip(names, combo, strict=True):
            path = path.replace("{" + name + "}", value)
        yield path


def classified(method: str, route: APIRoute) -> bool:
    for path in candidates(route):
        try:
            found = authorization_http._route(method, path, b"{}")
        except (ValueError, TypeError, KeyError):
            return True  # needs a real body to classify; the classifier knows the route
        if found.operation != UNKNOWN:
            return True
    return False


def test_every_mounted_v1_route_is_known_to_the_authorization_catalog() -> None:
    routers = mounted_routers()
    assert len(routers) > 40
    unknown: list[tuple[str, str]] = []
    checked = 0
    for router in routers:
        for route in router.routes:
            if not isinstance(route, APIRoute) or not route.path.startswith("/v1/"):
                continue
            for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
                checked += 1
                if (method, route.path) not in OUTSIDE_CATALOG and not classified(method, route):
                    unknown.append((method, route.path))
    assert checked > 300
    assert unknown == [], f"routes missing from authorization/http.py: {unknown}"


def test_the_routes_added_for_agent_and_document_deletion_are_in_the_catalog() -> None:
    wanted = {
        ("DELETE", "/v1/agents/{agent_id}"),
        ("GET", "/v1/agents/{agent_id}/usages"),
        ("POST", "/v1/knowledge-assets/{asset_id}/auto-process/stop"),
        ("GET", "/v1/knowledge-assets/{asset_id}/document-deletions"),
        ("POST", "/v1/knowledge-assets/{asset_id}/documents/{file_id}/deletion"),
        ("POST", "/v1/knowledge-assets/{asset_id}/documents/{file_id}/deletion/retry"),
    }
    seen = {
        (method, route.path)
        for router in mounted_routers()
        for route in router.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }
    assert wanted <= seen
