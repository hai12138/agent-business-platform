"""Static page capture is attributed, bounded, and independent of engine/model execution."""

from email.message import Message
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_content_extraction import record

from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.extraction import extract_document
from agent_platform_api.content.web_capture import CaptureWebSource, WebSourceTransport, web_url


def test_html_preserves_text_order_and_original_digest_without_active_content():
    raw = (
        '<html><head><title>元数据</title><script>bad()</script></head><body>'
        '<h1>报修说明</h1><p>提交后，由<strong>调度人员</strong>转交。</p>'
        '<script>ignored</script><p>处理完成后<br>关闭工单。 &amp; 留存记录</p></body></html>'
    ).encode()
    result = extract_document(record(raw, "text/html"), raw)
    assert (
        result.text == "报修说明\n\n提交后，由调度人员转交。\n\n处理完成后\n关闭工单。 & 留存记录"
    )
    assert result.profile == "platform-html-text/1" and not result.original_bytes
    assert [location.number for location in result.locations] == [1, 2, 3]
    assert (
        result.text.encode()[result.locations[1].start : result.locations[1].end].decode()
        == "提交后，由调度人员转交。"
    )


@pytest.mark.parametrize("raw", [b"<script>text</script>", b'<img src="never-fetch">', b"\xff"])
def test_empty_or_non_utf8_html_is_not_successful_source(raw):
    with pytest.raises(ContentError):
        extract_document(record(raw, "text/html"), raw)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/hosts",
        "https://u:p@example.test/",
        "https://example.test/#x",
        "https://example.test:99999/",
        "https://example.test/\r\nX:1",
    ],
)
def test_capture_url_rejects_non_web_or_ambiguous_endpoint(url):
    with pytest.raises(ContentError):
        web_url(url)


def test_capture_request_retains_exact_url_and_requires_test():
    value = CaptureWebSource(
        url="https://localhost:19443/source.html?v=1",
        name="网页来源",
        environment="TEST",
        idempotency_key=uuid4(),
    )
    assert value.url.endswith("?v=1")
    with pytest.raises(ValueError):
        CaptureWebSource(**{**value.model_dump(), "environment": "PROD"})


@pytest.fixture
def transport(monkeypatch):
    import agent_platform_api.content.web_capture as module

    sock = Mock()
    response = Mock(status=200)
    response.headers = Message()
    response.headers["Content-Type"] = "text/html; charset=utf-8"
    response.getheader.return_value = "identity"
    response.read.return_value = b"<p>retained source</p>"
    connection = Mock()
    connection.getresponse.return_value = response
    monkeypatch.setattr(
        module.socket, "getaddrinfo", lambda *args, **kw: [(2, 1, 6, "", ("localhost", 19443))]
    )
    monkeypatch.setattr(module.socket, "socket", lambda *args: sock)
    monkeypatch.setattr(module.http.client, "HTTPConnection", lambda *args, **kw: connection)
    deadline = Mock()
    deadline.resolve.side_effect = lambda fn: fn()
    monkeypatch.setattr(module, "NetworkDeadline", lambda *args: deadline)
    return SimpleNamespace(
        service=WebSourceTransport(),
        response=response,
        connection=connection,
        deadline=deadline,
        sock=sock,
    )


def test_transport_single_get_without_credentials_subresources_or_redirects(transport):
    assert (
        transport.service.fetch("http://localhost:19443/page?a=1", 100) == b"<p>retained source</p>"
    )
    args, kwargs = transport.connection.request.call_args
    assert args == ("GET", "/page?a=1")
    assert "Authorization" not in kwargs["headers"] and "Cookie" not in kwargs["headers"]
    transport.response.read.assert_called_once_with(101)
    transport.connection.close.assert_called_once()
    transport.deadline.close.assert_called_once()


def test_readonly_capture_can_use_the_authenticated_request_transaction(transport):
    from agent_platform_api.persistence.connection import _active

    token = _active.set(("synthetic-authenticated-request", Mock(), "exclusive"))
    try:
        assert transport.service.fetch("http://localhost:19443/page", 100)
    finally:
        _active.reset(token)
    assert transport.connection.request.call_count == 1


def test_address_fallback_precedes_the_only_http_get(transport, monkeypatch):
    import agent_platform_api.content.web_capture as module

    refused = Mock()
    refused.connect.side_effect = ConnectionRefusedError()
    monkeypatch.setattr(module.socket, "getaddrinfo", lambda *args, **kw: [
        (10, 1, 6, "", ("::1", 19443, 0, 0)),
        (2, 1, 6, "", ("localhost", 19443)),
    ])
    monkeypatch.setattr(module.socket, "socket", Mock(side_effect=[refused, transport.sock]))
    assert transport.service.fetch("http://localhost:19443/page", 100)
    refused.close.assert_called_once()
    assert transport.connection.request.call_count == 1


@pytest.mark.parametrize("failure", ["redirect", "oversize", "encoding", "type", "gzip", "lost"])
def test_transport_failure_never_saves_partial_or_redirected_page(transport, failure):
    if failure == "redirect":
        transport.response.status = 302
    elif failure == "oversize":
        transport.response.read.return_value = b"x" * 101
    elif failure == "encoding":
        transport.response.headers.replace_header("Content-Type", "text/html; charset=gbk")
    elif failure == "type":
        transport.response.headers.replace_header("Content-Type", "application/json")
    elif failure == "gzip":
        transport.response.getheader.return_value = "gzip"
    else:
        transport.response.read.side_effect = TimeoutError()
    with pytest.raises(ContentError):
        transport.service.fetch("http://localhost:19443/page", 100)
    assert transport.connection.request.call_count == 1
    transport.connection.close.assert_called_once()


def test_capture_routes_use_existing_authenticated_content_boundary():
    from agent_platform_api.authorization.http import _route

    assert _route("POST", "/v1/web-source-captures", b"").operation is None
    assert _route("GET", "/v1/files/" + str(uuid4()) + "/web-origin", b"").operation is None
