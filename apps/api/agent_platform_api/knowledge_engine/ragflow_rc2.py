"""Local HTTP client for the running RAGFlow v1.0.0-rc2 API.

This is not the frozen v0.27.2 codec and does not claim that dependency gate passed.
"""

import json
import math
import re
import unicodedata
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


class RagflowRC2Error(Exception):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def _identity(value: object) -> bool:
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _number(raw: str) -> float:
    result = float(raw)
    if not math.isfinite(result):
        raise ValueError("nonfinite_json_number")
    return result


def _constant(raw: str) -> None:
    raise ValueError("nonfinite_json_constant")


class RagflowRC2Client:
    def __init__(self, base: str, token: str, timeout: int = 20) -> None:
        self.base = base.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        content_type: str = "application/json",
    ) -> Any:
        request = Request(
            self.base + path,
            data=body,
            method=method,
            headers={"Authorization": "Bearer " + self.token, "Accept": "application/json"},
        )
        if body is not None:
            request.add_header("Content-Type", content_type)
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = response.read(1_048_577)
        except (HTTPError, URLError, TimeoutError) as error:
            raise RagflowRC2Error("ragflow_unreachable") from error
        if len(payload) > 1_048_576:
            raise RagflowRC2Error("ragflow_response_too_large")
        try:
            parsed = json.loads(
                payload.decode("utf-8", errors="strict"),
                object_pairs_hook=_object,
                parse_float=_number,
                parse_constant=_constant,
            )
        except (UnicodeError, ValueError) as error:
            raise RagflowRC2Error("ragflow_invalid_response") from error
        if (
            not isinstance(parsed, dict)
            or type(parsed.get("code")) is not int
            or parsed["code"] != 0
        ):
            raise RagflowRC2Error("ragflow_rejected")
        return parsed.get("data")

    def instances(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/api/v1/providers/Tongyi-Qianwen/instances")
        if not isinstance(data, list):
            raise RagflowRC2Error("ragflow_invalid_response")
        return [item for item in data if isinstance(item, dict)]

    def configure_tongyi(self, instance_id: str, api_key: str) -> None:
        body = json.dumps(
            {
                "api_key": api_key,
                "model_info": [
                    {"model_name": "text-embedding-v4", "model_type": ["embedding"]},
                    {"model_name": "qwen3-rerank", "model_type": ["rerank"]},
                ],
            },
            separators=(",", ":"),
        ).encode()
        self._request(
            "PUT",
            "/api/v1/providers/Tongyi-Qianwen/instances/" + instance_id,
            body=body,
        )

    def create_dataset(self, name: str) -> str:
        data = self._request(
            "POST",
            "/api/v1/datasets",
            body=json.dumps(
                {
                    "name": name,
                    "parse_type": 1,
                    "parser_id": "general",
                    "embedding_model": "text-embedding-v4@Tongyi-Qianwen",
                },
                separators=(",", ":"),
            ).encode(),
        )
        identity = data.get("id") if isinstance(data, dict) else None
        if not isinstance(identity, str) or not _identity(identity):
            raise RagflowRC2Error("ragflow_invalid_response")
        return identity

    def upload(self, dataset_id: str, filename: str, content: bytes) -> str:
        boundary = "ragflowboundary7f3a"
        encoded_name = quote(filename)
        preamble = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="source.md"; '
            f"filename*=UTF-8''{encoded_name}\r\n"
            "Content-Type: text/markdown\r\n\r\n"
        ).encode()
        body = preamble + content + f"\r\n--{boundary}--\r\n".encode()
        data = self._request(
            "POST",
            f"/api/v1/datasets/{dataset_id}/documents",
            body=body,
            content_type=f"multipart/form-data; boundary={boundary}",
        )
        if not isinstance(data, list) or not data or not isinstance(data[0], dict):
            raise RagflowRC2Error("ragflow_invalid_response")
        identity = data[0].get("id")
        if not isinstance(identity, str) or not identity:
            raise RagflowRC2Error("ragflow_invalid_response")
        return identity

    def parse(self, dataset_id: str, document_ids: list[str]) -> None:
        self._request(
            "POST",
            f"/api/v1/datasets/{dataset_id}/chunks",
            body=json.dumps({"document_ids": document_ids}, separators=(",", ":")).encode(),
        )

    def documents(self, dataset_id: str) -> list[dict[str, Any]]:
        data = self._request("GET", f"/api/v1/datasets/{dataset_id}/documents")
        docs = data.get("docs") if isinstance(data, dict) else data
        if not isinstance(docs, list):
            raise RagflowRC2Error("ragflow_invalid_response")
        return [item for item in docs if isinstance(item, dict)]

    def retrieve(
        self,
        dataset_id: str,
        document_ids: list[str],
        question: str,
        *,
        rerank_id: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        if (
            not _identity(dataset_id)
            or not isinstance(document_ids, list)
            or not 1 <= len(document_ids) <= 20
            or any(not _identity(identity) for identity in document_ids)
            or len(set(document_ids)) != len(document_ids)
            or not isinstance(question, str)
            or not 1 <= len(question) <= 500
            or not question.strip()
            or type(limit) is not int
            or not 1 <= limit <= 20
            or not isinstance(rerank_id, str)
        ):
            raise RagflowRC2Error("ragflow_invalid_request")
        body = {
            "question": question,
            "dataset_ids": [dataset_id],
            "document_ids": document_ids,
            "page": 1,
            "page_size": limit,
            "similarity_threshold": 0.1,
            "vector_similarity_weight": 0.3,
            "knn_top_k": 64,
            "knn_num_candidates": 128,
            "rerank_candidates_count": 64,
            "keyword": False,
            "highlight": False,
            "cross_languages": [],
            "use_kg": False,
            "toc_enhance": False,
            "include_knowledge_compilation": False,
            "rerank_id": rerank_id,
        }
        data = self._request(
            "POST",
            "/api/v1/retrieval",
            body=json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode(),
        )
        chunks = data.get("chunks") if isinstance(data, dict) else None
        if not isinstance(chunks, list) or len(chunks) > limit:
            raise RagflowRC2Error("ragflow_invalid_response")
        seen: set[str] = set()
        result: list[dict[str, Any]] = []
        for chunk in chunks:
            if not isinstance(chunk, dict):
                raise RagflowRC2Error("ragflow_invalid_response")
            identity, document, content, score = (
                chunk.get("id"),
                chunk.get("document_id"),
                chunk.get("content"),
                chunk.get("similarity"),
            )
            if (
                chunk.get("dataset_id") != dataset_id
                or not isinstance(document, str)
                or document not in document_ids
                or not isinstance(identity, str)
                or not _identity(identity)
                or identity in seen
                or not isinstance(content, str)
                or not 1 <= len(content) <= 16000
                or not content.strip()
                or any(
                    unicodedata.category(c) in ("Cc", "Cs") and c not in "\t\r\n"
                    for c in content
                )
                or (
                    score is not None
                    and (
                        type(score) not in (int, float)
                        or not -float("inf") < score < float("inf")
                    )
                )
            ):
                raise RagflowRC2Error("ragflow_invalid_response")
            seen.add(identity)
            result.append(chunk)
        return result
