"""Normal rc2 ingestion of retained, versioned text projections; no network or admission."""

from dataclasses import dataclass, field
from hashlib import sha256
from uuid import UUID

from agent_platform_api.content.extraction import DocumentText
from agent_platform_api.content_provider.codec import decode
from agent_platform_api.content_provider.domain import canonical

from .domain import KnowledgeEngineError
from .rc2_codec import Rc2WireRequest, Rc2WireResponse, _data, _id, _json_request


@dataclass(frozen=True)
class DocumentProgress:
    """What rc2's document record says about one document's ingestion (no engine text)."""

    status: str
    percent: int | None
    failure: str | None  # "embedding" | "engine" | None


_EMBEDDING_FAILURE_MARKS = ("embeddings api error", "tokenizer")


@dataclass(frozen=True)
class NormalChunkPage:
    document_id: str
    dataset_id: str
    total: int
    page: int
    chunk_ids: tuple[str, ...]
    texts: tuple[str, ...] = field(repr=False)
    response_sha256: str


def projection_filename(file_id: UUID) -> str:
    return "file-" + file_id.hex + ".txt"


class NormalRc2Codec:
    """Original PDF/DOCX bytes stay in File storage; rc2 indexes the attributed text projection.

    TXT/MD use their unchanged UTF-8 text. Literal Markdown is indexed as text, so original
    punctuation/markup is not silently discarded. Source-format rendering remains a separate view.
    """

    def create_dataset(self, command_id: UUID, embedding: str) -> Rc2WireRequest:
        embedding = _id(embedding)
        return _json_request(
            "/api/v1/datasets",
            {
                "name": "knowledge-command-" + str(command_id),
                "parse_type": 1,
                "parser_id": "general",
                "embedding_model": embedding,
            },
        )

    def dataset_id(self, command_id: UUID, response: Rc2WireResponse) -> str:
        data = _data(response)
        if not isinstance(data, dict) or data.get("name") != "knowledge-command-" + str(command_id):
            raise KnowledgeEngineError("invalid_rc2_dataset_response")
        return _id(data.get("id"))

    def find_dataset(self, command_id: UUID) -> Rc2WireRequest:
        return Rc2WireRequest(
            "GET",
            "/api/v1/datasets?name=knowledge-command-" + str(command_id) + "&page=1&page_size=2",
        )

    def recovered_dataset(
        self,
        command_id: UUID,
        embedding: str,
        response: Rc2WireResponse,
        *,
        embedding_display: str | None = None,
    ) -> bytes:
        # Selected rc2's dataset list adds total_datasets outside data; old _data deliberately
        # does not accept that envelope. Decode this endpoint separately without relaxing it.
        value = decode(response.body, 1048576)
        data = value.get("data")
        if (
            response.status != 200
            or type(value.get("code")) is not int
            or value["code"] != 0
            or set(value) - {"code", "data", "total_datasets", "message"}
            or type(value.get("total_datasets")) is not int
            or value["total_datasets"] != 1
            or not isinstance(data, list)
            or len(data) != 1
            or not isinstance(data[0], dict)
            or data[0].get("name") != "knowledge-command-" + str(command_id)
            or data[0].get("embedding_model") not in {embedding, embedding_display or embedding}
            or data[0].get("parser_id") != "general"
            or data[0].get("pipeline_id") not in (None, "")
        ):
            raise KnowledgeEngineError("rc2_original_dataset_unverified")
        _id(data[0].get("id"))
        return canonical({"code": 0, "data": data[0]})

    def find_document(self, dataset: str, projection: DocumentText) -> Rc2WireRequest:
        return Rc2WireRequest(
            "GET",
            f"/api/v1/datasets/{_id(dataset)}/documents?name="
            + projection_filename(projection.file_id)
            + "&page=1&page_size=2",
        )

    def recovered_document(
        self, dataset: str, projection: DocumentText, response: Rc2WireResponse
    ) -> bytes:
        data = _data(response)
        if (
            not isinstance(data, dict)
            or type(data.get("total")) is not int
            or data["total"] != 1
            or not isinstance(data.get("docs"), list)
            or len(data["docs"]) != 1
        ):
            raise KnowledgeEngineError("rc2_original_document_unverified")
        result = canonical({"code": 0, "data": data["docs"]})
        self.document_id(dataset, projection, Rc2WireResponse(200, result))
        record = data["docs"][0]
        if record.get("status") != "1" or record.get("size") != projection.byte_length:
            raise KnowledgeEngineError("rc2_original_document_unverified")
        return result

    def parse_ack(self, response: Rc2WireResponse) -> None:
        if _data(response) is not None:
            raise KnowledgeEngineError("invalid_rc2_parse_response")

    def upload_projection(self, dataset: str, projection: DocumentText) -> Rc2WireRequest:
        dataset = _id(dataset)
        try:
            content = projection.text.encode("utf-8")
        except UnicodeError:
            raise KnowledgeEngineError("invalid_rc2_source_bytes") from None
        if (
            not 0 < len(content) <= 2 * 1024 * 1024
            or len(content) != projection.byte_length
            or sha256(content).hexdigest() != projection.text_sha256
        ):
            raise KnowledgeEngineError("invalid_rc2_source_bytes")
        boundary = "rc2-" + projection.text_sha256
        if boundary.encode() in content:
            raise KnowledgeEngineError("invalid_rc2_multipart_boundary")
        head = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="{projection_filename(projection.file_id)}"\r\n'
            "Content-Type: text/plain\r\n\r\n"
        ).encode()
        return Rc2WireRequest(
            "POST",
            f"/api/v1/datasets/{dataset}/documents",
            head + content + f"\r\n--{boundary}--\r\n".encode(),
            "multipart/form-data; boundary=" + boundary,
        )

    def document_id(self, dataset: str, projection: DocumentText, response: Rc2WireResponse) -> str:
        data = _data(response)
        if (
            not isinstance(data, list)
            or len(data) != 1
            or not isinstance(data[0], dict)
            or data[0].get("dataset_id") != _id(dataset)
            or data[0].get("name") != projection_filename(projection.file_id)
        ):
            raise KnowledgeEngineError("foreign_rc2_upload_response")
        return _id(data[0].get("id"))

    def document_status(self, dataset: str, document: str) -> Rc2WireRequest:
        return Rc2WireRequest(
            "GET",
            f"/api/v1/datasets/{_id(dataset)}/documents?id={_id(document)}&page=1&page_size=1",
        )

    def decode_status(self, dataset: str, document: str, response: Rc2WireResponse) -> str:
        return self.decode_progress(dataset, document, response).status

    def decode_progress(
        self, dataset: str, document: str, response: Rc2WireResponse
    ) -> DocumentProgress:
        """Ingestion status plus rc2's own `progress` (0..1, negative once the task failed) and a
        classification of `progress_msg`; the message text itself is dropped."""
        data = _data(response)
        if (
            not isinstance(data, dict)
            or type(data.get("total")) is not int
            or data["total"] != 1
            or not isinstance(data.get("docs"), list)
            or len(data["docs"]) != 1
        ):
            raise KnowledgeEngineError("invalid_rc2_document_status")
        record = data["docs"][0]
        if (
            not isinstance(record, dict)
            or record.get("id") != _id(document)
            or record.get("dataset_id") != _id(dataset)
            or record.get("status") != "1"
        ):
            raise KnowledgeEngineError("foreign_rc2_document_status")
        status = record.get("ingestion_status")
        if status not in (
            "UNSTART",
            "CREATED",
            "SCHEDULED",
            "RUNNING",
            "STOPPING",
            "COMPLETED",
            "FAILED",
            "STOPPED",
        ):
            raise KnowledgeEngineError("invalid_rc2_document_status")
        raw = record.get("progress")
        number = float(raw) if isinstance(raw, int | float) and not isinstance(raw, bool) else None
        message = record.get("progress_msg")
        failed = status == "FAILED" or (number is not None and number < 0 and status != "COMPLETED")
        failure = None
        if failed:
            text = message.lower() if isinstance(message, str) else ""
            failure = (
                "embedding" if any(mark in text for mark in _EMBEDDING_FAILURE_MARKS) else "engine"
            )
        percent = (
            100
            if status == "COMPLETED"
            else None
            if number is None or number < 0
            else max(0, min(100, int(number * 100)))
        )
        return DocumentProgress("FAILED" if failed else str(status), percent, failure)

    def chunks(self, dataset: str, document: str, page: int) -> Rc2WireRequest:
        if type(page) is not int or not 1 <= page <= 50:
            raise KnowledgeEngineError("invalid_rc2_chunk_page")
        return Rc2WireRequest(
            "GET",
            f"/api/v1/datasets/{_id(dataset)}/documents/{_id(document)}"
            f"/chunks?page={page}&page_size=20",
        )

    def decode_chunks(
        self, dataset: str, document: str, page: int, response: Rc2WireResponse
    ) -> NormalChunkPage:
        self.chunks(dataset, document, page)
        data = _data(response)
        if not isinstance(data, dict):
            raise KnowledgeEngineError("invalid_rc2_chunk_page")
        total, chunks, record = data.get("total"), data.get("chunks"), data.get("doc")
        if (
            type(total) is not int
            or not 1 <= total <= 1000
            or page > (total + 19) // 20
            or not isinstance(chunks, list)
            or len(chunks) != min(20, max(0, total - (page - 1) * 20))
            or not isinstance(record, dict)
            or record.get("id") != _id(document)
            or record.get("dataset_id") != _id(dataset)
            or record.get("status") != "1"
            or record.get("ingestion_status") != "COMPLETED"
            or type(record.get("chunk_count")) is not int
            or record["chunk_count"] != total
            or record.get("chunk_method") != "general"
        ):
            raise KnowledgeEngineError("incomplete_rc2_readback")
        identities, contents = [], []
        for chunk in chunks:
            if (
                not isinstance(chunk, dict)
                or chunk.get("available") is not True
                or chunk.get("image_id") not in (None, "")
                or chunk.get("doc_type_kwd") not in (None, "", "text")
            ):
                raise KnowledgeEngineError("invalid_rc2_source_chunk")
            identity, text = _id(chunk.get("chunk_id")), chunk.get("content_with_weight")
            if (
                identity in identities
                or not isinstance(text, str)
                or not text.strip()
                or len(text.encode("utf-8")) > 65536
            ):
                raise KnowledgeEngineError("invalid_rc2_source_chunk")
            identities.append(identity)
            contents.append(text)
        return NormalChunkPage(
            document,
            dataset,
            total,
            page,
            tuple(identities),
            tuple(contents),
            sha256(response.body).hexdigest(),
        )
