import asyncio
import json

import pytest

from agent_platform_api.business.policy_http import (
    policy_error,
    policy_response_send,
    policy_write_error,
)

ROOT = "/v1/businesses/synthetic/permission-policies"
CODES = ["policy_etag_conflict", "policy_idempotency_conflict", "policy_state_conflict",
         "policy_dependency_unavailable"]


def transform(status, payload, chunked=False, path=ROOT):
    messages = []

    async def run():
        async def send(message):
            messages.append(message)
        private = policy_response_send(path, send)
        await private({"type": "http.response.start", "status": status,
                       "headers": [(b"x-private", b"private-failure-detail")]})
        if chunked:
            await private({"type": "http.response.body", "body": payload[:9], "more_body": True})
        await private({"type": "http.response.body", "body": payload[9:] if chunked else payload,
                       "more_body": False})
    asyncio.run(run())
    return messages


@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("chunked", [False, True])
def test_finite_conflicts_are_regenerated_without_private_body_or_headers(code, chunked):
    body = json.dumps({"detail": {"code": code, "message": "private-failure-detail",
                                 "roles": ["hidden"]}, "actor": "hidden"}).encode()
    messages = transform(409, body, chunked)
    assert len(messages) == 2 and messages[0]["status"] == 409
    assert messages[1]["body"] == policy_write_error(code).body
    assert b"private-failure-detail" not in str(messages).encode()
    headers = dict(messages[0]["headers"])
    assert headers[b"cache-control"] == b"no-store" and headers[b"pragma"] == b"no-cache"
    assert int(headers[b"content-length"]) == len(messages[1]["body"])


@pytest.mark.parametrize("body", [b'[]', b'null', b'not-json', b'\xff', b'{}',
    b'{"detail":{"code":[]}}', b'{"detail":{"code":"private-failure-detail"}}',
    b'[' * 1500, b' ' * 2049 + b'{"detail":{"code":"policy_etag_conflict"}}'])
def test_unknown_malformed_or_oversized_conflict_is_safe_unavailable(body):
    messages = transform(409, body, True)
    assert messages[0]["status"] == 503 and messages[1]["body"] == policy_error(503).body
    assert policy_write_error("private-failure-detail").status_code == 503


@pytest.mark.parametrize("status", [401, 403, 404, 422, 503])
def test_original_errors_and_bearer_challenge_remain_closed(status):
    messages = transform(status, b'private-failure-detail', True)
    assert messages[0]["status"] == status and messages[1]["body"] == policy_error(status).body
    assert b"private-failure-detail" not in str(messages).encode()
    if status == 401:
        assert dict(messages[0]["headers"])[b"www-authenticate"] == b"Bearer"
    assert transform(status, b'original', path="/v1/other")[1]["body"] == b'original'
