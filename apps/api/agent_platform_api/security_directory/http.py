import re

from starlette.types import Message, Send


def is_directory_read(method: str, path: str) -> bool:
    """Classify exact read routes, including malformed parent IDs for error privacy."""
    return method == "GET" and (
        path in ("/v1/identity-providers", "/v1/organizations", "/v1/service-identities")
        or re.fullmatch(
            r"/v1/(?:platform-users/[^/]+/identity-bindings|organizations/[^/]+/units)", path
        )
        is not None
    )


def directory_response_send(method: str, path: str, send: Send) -> Send:
    """Prevent caching on success or middleware errors without changing body limits."""
    if not is_directory_read(method, path):
        return send

    async def private_send(message: Message) -> None:
        if message["type"] == "http.response.start":
            message = dict(message)
            message["headers"] = [
                (key, value)
                for key, value in message.get("headers", [])
                if key.lower() not in (b"cache-control", b"pragma")
            ] + [(b"cache-control", b"no-store"), (b"pragma", b"no-cache")]
        await send(message)

    return private_send
