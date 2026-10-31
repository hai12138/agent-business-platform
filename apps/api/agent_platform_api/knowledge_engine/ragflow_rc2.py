"""Local HTTP client for the running RAGFlow v1.0.0-rc2 API.

This is not the frozen v0.27.2 codec and does not claim that dependency gate passed.
"""

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


class RagflowRC2Error(Exception):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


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
            parsed = json.loads(payload)
        except json.JSONDecodeError as error:
            raise RagflowRC2Error("ragflow_invalid_response") from error
        if not isinstance(parsed, dict) or parsed.get("code") not in (0, None):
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
                    "parser_id": "naive",
                    "embedding_model": "text-embedding-v4@Tongyi-Qianwen",
                },
                separators=(",", ":"),
            ).encode(),
        )
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            raise RagflowRC2Error("ragflow_invalid_response")
        return data["id"]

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
        body = {
            "question": question,
            "dataset_ids": [dataset_id],
            "document_ids": document_ids,
            "page": 1,
            "page_size": limit,
            "similarity_threshold": 0.1,
            "vector_similarity_weight": 0.3,
            "keyword": False,
            "highlight": False,
            "rerank_id": rerank_id,
        }
        data = self._request(
            "POST",
            "/api/v1/retrieval",
            body=json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode(),
        )
        chunks = data.get("chunks") if isinstance(data, dict) else None
        if not isinstance(chunks, list):
            raise RagflowRC2Error("ragflow_invalid_response")
        return [item for item in chunks if isinstance(item, dict)]
