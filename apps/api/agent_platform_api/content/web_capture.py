"""Explicit single-page capture with retained HTML, URL and normal File receipts."""

import http.client
import socket
import ssl
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from typing import Literal, Self
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from pydantic import Field, model_validator

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.provider_execution.deadline import NetworkDeadline

from .domain import Command, CommandReceipt, ContentError, FileRecord, Upload, digest
from .extraction import extract_document
from .service import INSTALLATION, ContentService


def web_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
            or not 1 <= (parsed.port or (443 if parsed.scheme == "https" else 80)) <= 65535
            or len(value) > 2000
            or any(ord(c) <= 32 or ord(c) >= 127 for c in value)
        ):
            raise ValueError
        return value
    except ValueError:
        raise ContentError("web_source_url_invalid", 422) from None


class CaptureWebSource(Command):
    url: str = Field(min_length=1, max_length=2000)
    name: str = Field(min_length=1, max_length=160)
    environment: Literal["TEST"]

    @model_validator(mode="after")
    def valid(self) -> Self:
        web_url(self.url)
        Upload(
            name=self.name,
            media_type="text/plain",
            environment=self.environment,
            content_base64="",
            idempotency_key=self.idempotency_key,
        )
        return self


class WebOrigin(Definition):
    file_id: UUID
    url: str
    captured_at: datetime
    response_status: Literal[200] = 200
    media_type: Literal["text/html"] = "text/html"
    encoding: Literal["utf-8"] = "utf-8"


class WebSourceTransport:
    def __init__(self, context: ssl.SSLContext | None = None) -> None:
        self.context = context or ssl.create_default_context()

    def fetch(self, url: str, maximum: int) -> bytes:
        # The authenticated HTTP boundary owns the current-authority transaction.
        # This bounded, credential-free GET reads a source; it is not a provider
        # dispatch or an external write and needs no dispatch-claim transaction.
        parsed = urlsplit(web_url(url))
        host = parsed.hostname
        assert host is not None
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        deadline = NetworkDeadline(20)
        connection = http.client.HTTPConnection(host, port, timeout=20)
        raw: socket.socket | None = None
        try:
            addresses = deadline.resolve(
                lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            )
            if not addresses:
                raise OSError
            for family, kind, protocol, _, address in addresses:
                raw = socket.socket(family, kind, protocol)
                deadline.track(raw)
                try:
                    raw.connect(address)
                    break
                except OSError:
                    raw.close()
                    deadline.remaining()
            else:
                raise OSError("web_source_connection_unavailable")
            # Address fallback happens only before any HTTP request is sent.
            if parsed.scheme == "https":
                secured = self.context.wrap_socket(
                    raw, server_hostname=host, do_handshake_on_connect=False
                )
                deadline.track(secured)
                secured.do_handshake()
                connection.sock = secured
            else:
                connection.sock = raw
            connection.request(
                "GET",
                (parsed.path or "/") + ("?" + parsed.query if parsed.query else ""),
                headers={
                    "Accept": "text/html",
                    "Accept-Encoding": "identity",
                    "Connection": "close",
                    "User-Agent": "PlatformKnowledgeCapture/1",
                },
            )
            response = connection.getresponse()
            if response.status != 200:
                raise ContentError("web_source_http_status", 422)
            if (
                response.headers.get_content_type() != "text/html"
                or response.headers.get_content_charset("utf-8").lower() not in ("utf-8", "utf8")
                or response.getheader("Content-Encoding", "identity") != "identity"
            ):
                raise ContentError("web_source_format_unavailable", 422)
            data = response.read(maximum + 1)
            deadline.remaining()
            if not 0 < len(data) <= maximum:
                raise ContentError("invalid_file_size", 413)
            data.decode("utf-8-sig", errors="strict")
            return data
        except ContentError:
            raise
        except UnicodeError:
            raise ContentError("web_source_format_unavailable", 422) from None
        except (OSError, TimeoutError, http.client.HTTPException, ValueError):
            raise ContentError("web_source_fetch_failed", 502) from None
        finally:
            connection.close()
            if raw is not None:
                raw.close()
            deadline.close()


class WebCaptureService:
    def __init__(self, content: ContentService, fetch: Callable[[str, int], bytes]) -> None:
        self.content, self.repository, self.fetch = content, content.repository, fetch

    def _old(self, body: CaptureWebSource, actor: Subject, trace: UUID) -> CommandReceipt | None:
        self.content.require(actor, "file", "create", None, body.environment, trace)
        return self.repository.receipt(
            actor.id,
            "file.create",
            INSTALLATION,
            body.idempotency_key,
            digest({"capture_web": body.model_dump(mode="json")}),
        )

    def capture(self, body: CaptureWebSource, actor: Subject, trace: UUID) -> CommandReceipt:
        with self.repository.transaction():
            old = self._old(body, actor, trace)
            if old:
                return old
        data = self.fetch(body.url, self.content.settings.file_max_bytes)
        if type(data) is not bytes or not 0 < len(data) <= self.content.settings.file_max_bytes:
            raise ContentError("invalid_file_size", 413)
        identity = uuid4()
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
            platform_connection(self.repository.dsn) as connection,
        ):
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (str(actor.id) + ":" + str(body.idempotency_key),),
            )
            old = self._old(body, actor, trace)
            if old:
                return old
            now = connection.execute("SELECT clock_timestamp()").fetchone()
            assert now is not None
            record = FileRecord(
                id=identity,
                owner_id=actor.id,
                environment=body.environment,
                name=body.name,
                media_type="text/html",
                byte_length=len(data),
                sha256=sha256(data).hexdigest(),
                disabled=False,
                created_at=now[0],
                trace_id=trace,
            )
            extract_document(record, data)
            event = self.repository.event("file.created", identity, actor.id, trace)
            self.repository.store_file(
                identity,
                actor.id,
                body.environment,
                body.name,
                "text/html",
                data,
                record.sha256,
                trace,
                event,
                self.content.settings.stored_bytes_limit,
            )
            connection.execute(
                "INSERT INTO platform_content.web_origin(file_id,url,captured_at) "
                "VALUES (%s,%s,%s)",
                (identity, body.url, now[0]),
            )
            return self.repository.accept(
                actor.id,
                "file.create",
                INSTALLATION,
                body.idempotency_key,
                identity,
                identity,
                body.environment,
                digest({"capture_web": body.model_dump(mode="json")}),
                event,
            )

    def origin(self, identity: UUID, actor: Subject, trace: UUID) -> WebOrigin:
        with self.repository.transaction():
            record = self.content.file(identity, actor, trace)
            if record.disabled:
                raise ContentError("file_disabled")
            with platform_connection(self.repository.dsn, row_factory=dict_row) as connection:
                row = connection.execute(
                    "SELECT file_id,url,captured_at FROM platform_content.web_origin "
                    "WHERE file_id=%s",
                    (identity,),
                ).fetchone()
            if row is None:
                raise ContentError("web_source_origin_not_found", 404)
            return WebOrigin.model_validate(row)
