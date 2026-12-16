"""Send a platform knowledge draft to the local RAGFlow engine and read it back."""

from pathlib import Path
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.knowledge_engine.ragflow_rc2 import RagflowRC2Client, RagflowRC2Error
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.persistence.connection import platform_connection

from .document_deletion import deleted_in
from .domain import AssetRecord, ContentError
from .service import ContentService

_DEFAULT_INSTANCE = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
_READY = {"DONE", "COMPLETED"}
_RUNNING = {"UNSTART", "RUNNING", "SCHEDULE"}
_FAILED = {"FAIL", "FAILED", "CANCEL"}


def _message(status: str, chunks: int) -> str:
    if status in _READY and chunks > 0:
        return f"已解析并建立索引 · {chunks} 个片段"
    if status in _RUNNING:
        return "正在解析并建立索引"
    if status in _FAILED:
        return "知识引擎未能完成解析，请核对向量模型账户后重试"
    if status == "NONE":
        return "尚未提交到知识引擎"
    return "解析状态待确认"


class RagflowIndexService:
    def __init__(
        self,
        content: ContentService,
        credentials: ModelCredentialService,
        token_file: str,
        base: str,
    ) -> None:
        self.content = content
        self.credentials = credentials
        self.token_file = token_file
        self.base = base
        self._ensure_table()

    def _client(self) -> RagflowRC2Client:
        token = Path(self.token_file).read_text().strip()
        if not token:
            raise ContentError("knowledge_engine_unavailable", 503)
        return RagflowRC2Client(self.base, token)

    def _ensure_table(self) -> None:
        with platform_connection(self.content.repository.dsn) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS platform_content.engine_binding ("
                "asset_id uuid NOT NULL, revision integer NOT NULL, source_id uuid NOT NULL, "
                "file_id uuid NOT NULL, sha256 text NOT NULL, dataset_id text NOT NULL, "
                "document_id text NOT NULL, PRIMARY KEY (asset_id, revision, source_id))"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS platform_content.publication ("
                "asset_id uuid NOT NULL, revision integer NOT NULL, coverage jsonb NOT NULL, "
                "actor_id uuid NOT NULL, trace_id uuid NOT NULL, "
                "created_at timestamptz NOT NULL DEFAULT clock_timestamp(), "
                "PRIMARY KEY (asset_id, revision))"
            )

    def _bindings(self, asset_id: UUID, revision: int) -> list[dict[str, Any]]:
        with platform_connection(self.content.repository.dsn) as connection:
            rows = connection.execute(
                "SELECT source_id, file_id, sha256, dataset_id, document_id "
                "FROM platform_content.engine_binding WHERE asset_id=%s AND revision=%s "
                "ORDER BY source_id",
                (asset_id, revision),
            ).fetchall()
        return [
            {
                "source_id": row[0],
                "file_id": row[1],
                "sha256": row[2],
                "dataset_id": row[3],
                "document_id": row[4],
            }
            for row in rows
        ]

    def _save(
        self,
        asset: AssetRecord,
        source_id: UUID,
        file_id: UUID,
        sha: str,
        dataset: str,
        document: str,
    ) -> None:
        with platform_connection(self.content.repository.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.engine_binding "
                "(asset_id, revision, source_id, file_id, sha256, dataset_id, document_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (asset_id, revision, source_id) DO UPDATE SET "
                "file_id=EXCLUDED.file_id, sha256=EXCLUDED.sha256, "
                "dataset_id=EXCLUDED.dataset_id, document_id=EXCLUDED.document_id",
                (asset.id, asset.revision, source_id, file_id, sha, dataset, document),
            )

    def _generation(self, registry_id: UUID, revision: int) -> UUID:
        with platform_connection(self.content.repository.dsn) as connection:
            row = connection.execute(
                "SELECT b.generation FROM platform_model_credentials.binding_revision b "
                "JOIN platform_model_credentials.connection_test t ON t.generation=b.generation "
                "WHERE b.registry_id=%s AND b.registry_revision=%s AND NOT b.revoked "
                "AND t.status='passed' AND t.evidence_kind='real_provider' "
                "ORDER BY t.created_at DESC LIMIT 1",
                (registry_id, revision),
            ).fetchone()
        if row is None:
            raise ContentError("knowledge_model_not_admitted")
        generation = row[0]
        if not isinstance(generation, UUID):
            raise ContentError("knowledge_model_not_admitted")
        return generation

    def _configure(
        self, asset: AssetRecord, actor: Subject, trace: UUID, client: RagflowRC2Client
    ) -> None:
        selection = asset.embedding_model
        if selection is None or asset.environment != "TEST":
            raise ContentError("knowledge_model_not_admitted")
        generation = self._generation(selection.id, selection.revision)
        try:
            secret = self.credentials.resolve_for_use(
                selection.id, selection.revision, generation, actor, trace
            ).get_secret_value()
        except CredentialError as error:
            raise ContentError("knowledge_engine_unavailable", 503) from error
        try:
            known = {item.get("instance_name"): item.get("id") for item in client.instances()}
            instance_id = known.get("default") or _DEFAULT_INSTANCE
            if not isinstance(instance_id, str) or not instance_id:
                raise ContentError("knowledge_engine_unavailable", 503)
            client.configure_tongyi(instance_id, secret)
        finally:
            del secret

    def _observe(
        self, asset: AssetRecord, client: RagflowRC2Client | None = None
    ) -> dict[str, Any]:
        rows = self._bindings(asset.id, asset.revision)
        if not rows:
            return {
                "revision": asset.revision,
                "status": "NONE",
                "chunk_count": 0,
                "ready": False,
                "message": _message("NONE", 0),
            }
        documents = (client or self._client()).documents(rows[0]["dataset_id"])
        by_id = {item.get("id"): item for item in documents}
        statuses: list[str] = []
        chunks = 0
        for row in rows:
            document = by_id.get(row["document_id"]) or {}
            status = str(document.get("ingestion_status") or "UNSTART")
            statuses.append(status)
            count = document.get("chunk_count")
            if isinstance(count, int):
                chunks += count
        if statuses and all(item in _READY for item in statuses) and chunks > 0:
            current = "DONE"
        elif any(item in _FAILED for item in statuses):
            current = "FAILED"
        elif any(item in _RUNNING for item in statuses):
            current = "RUNNING"
        else:
            current = statuses[0] if statuses else "NONE"
        return {
            "revision": asset.revision,
            "status": current,
            "chunk_count": chunks,
            "ready": current == "DONE",
            "message": _message(current, chunks),
        }

    def status(self, asset_id: UUID, actor: Subject, trace: UUID) -> dict[str, Any]:
        asset = self.content.asset(asset_id, actor, trace)
        self.content.require(actor, "knowledge_asset", "read", asset_id, asset.environment, trace)
        if not self._bindings(asset.id, asset.revision):
            return {
                "revision": asset.revision,
                "status": "NONE",
                "chunk_count": 0,
                "ready": False,
                "message": _message("NONE", 0),
            }
        try:
            return self._observe(asset)
        except RagflowRC2Error as error:
            raise ContentError(error.code, 503) from error

    def build(self, asset_id: UUID, actor: Subject, trace: UUID) -> dict[str, Any]:
        asset = self.content.asset(asset_id, actor, trace)
        self.content.require(actor, "knowledge_asset", "ingest", asset_id, asset.environment, trace)
        if asset.disabled or not asset.sources or asset.embedding_model is None:
            raise ContentError("knowledge_sources_required")
        try:
            client = self._client()
            self._configure(asset, actor, trace, client)
            existing = self._bindings(asset.id, asset.revision)
            dataset_id = existing[0]["dataset_id"] if existing else client.create_dataset(
                f"platform-{asset.id}-{asset.revision}"
            )
            known = {row["source_id"]: row for row in existing}
            for source in asset.sources:
                saved = known.get(source.id)
                if saved is not None and saved["sha256"] == source.sha256:
                    continue
                document_id = client.upload(
                    dataset_id,
                    source.label,
                    self.content.repository.read_bytes(source.file_id),
                )
                self._save(asset, source.id, source.file_id, source.sha256, dataset_id, document_id)
            current = self._bindings(asset.id, asset.revision)
            client.parse(dataset_id, [row["document_id"] for row in current])
            return self._observe(asset, client)
        except RagflowRC2Error as error:
            raise ContentError(error.code, 503) from error

    def publish(
        self,
        asset_id: UUID,
        expected_revision: int,
        coverage: list[str],
        actor: Subject,
        trace: UUID,
    ) -> dict[str, Any]:
        asset = self.content.asset(asset_id, actor, trace)
        self.content.require(actor, "knowledge_asset", "update", asset_id, asset.environment, trace)
        if asset.revision != expected_revision or asset.disabled:
            raise ContentError("content_revision_conflict")
        statements: list[str] = []
        for item in coverage:
            text = item.strip()
            if not text or len(text) > 200 or text in statements:
                raise ContentError("invalid_content_input", 422)
            statements.append(text)
        if not 1 <= len(statements) <= 8:
            raise ContentError("invalid_content_input", 422)
        try:
            observed = self._observe(asset)
        except RagflowRC2Error as error:
            raise ContentError(error.code, 503) from error
        if not observed["ready"]:
            raise ContentError("knowledge_index_not_ready")
        with platform_connection(self.content.repository.dsn) as connection:
            current = connection.execute(
                "SELECT coverage FROM platform_content.publication "
                "WHERE asset_id=%s AND revision=%s",
                (asset.id, asset.revision),
            ).fetchone()
            if current is not None and list(current[0]) != statements:
                raise ContentError("content_revision_conflict")
            if current is None:
                connection.execute(
                    "INSERT INTO platform_content.publication "
                    "(asset_id, revision, coverage, actor_id, trace_id) VALUES (%s,%s,%s,%s,%s)",
                    (asset.id, asset.revision, Jsonb(statements), actor.id, trace),
                )
        return {
            "revision": asset.revision,
            "published": True,
            "coverage": statements,
            "message": f"知识版本 {asset.revision} 已发布，可绑定到业务需求",
        }

    def retrieve(
        self, asset_id: UUID, query: str, limit: int, actor: Subject, trace: UUID
    ) -> dict[str, Any]:
        asset = self.content.asset(asset_id, actor, trace)
        self.content.require(actor, "knowledge_asset", "read", asset_id, asset.environment, trace)
        question = query
        if (
            not isinstance(question, str)
            or not 1 <= len(question) <= 500
            or not question.strip()
            or type(limit) is not int
            or not 1 <= limit <= 10
        ):
            raise ContentError("invalid_content_input", 422)
        try:
            client = self._client()
            observed = self._observe(asset, client)
            if not observed["ready"]:
                raise ContentError("knowledge_index_not_ready")
            gone = deleted_in(self.content, asset.id)
            bound = self._bindings(asset.id, asset.revision)
            rows = [row for row in bound if row["file_id"] not in gone]
            sources = {s.id: s for s in asset.sources if s.file_id not in gone}
            if not sources:
                return {"revision": asset.revision, "hits": []}
            labels: dict[str, str] = {}
            datasets: set[str] = set()
            mapped_sources: set[UUID] = set()
            for row in rows:
                source = sources.get(row["source_id"])
                if (
                    source is None
                    or source.id in mapped_sources
                    or source.file_id != row["file_id"]
                    or source.sha256 != row["sha256"]
                    or not isinstance(row["dataset_id"], str)
                    or not isinstance(row["document_id"], str)
                    or row["document_id"] in labels
                ):
                    raise RagflowRC2Error("ragflow_invalid_mapping")
                mapped_sources.add(source.id)
                datasets.add(row["dataset_id"])
                labels[row["document_id"]] = source.label
            if len(datasets) != 1 or mapped_sources != set(sources):
                raise RagflowRC2Error("ragflow_invalid_mapping")
            dataset = next(iter(datasets))
            rerank = "qwen3-rerank@Tongyi-Qianwen" if asset.reranker_model is not None else ""
            chunks = client.retrieve(
                dataset,
                [row["document_id"] for row in rows],
                question,
                rerank_id=rerank,
                limit=limit,
            )
        except RagflowRC2Error as error:
            raise ContentError(error.code, 503) from error
        if len(chunks) > limit:
            raise ContentError("ragflow_invalid_response", 503)
        hits = []
        for chunk in chunks:
            document, text, score = (
                chunk.get("document_id"),
                chunk.get("content"),
                chunk.get("similarity"),
            )
            if (
                chunk.get("dataset_id") != dataset
                or not isinstance(document, str)
                or document not in labels
                or not isinstance(text, str)
                or not text.strip()
                or (
                    score is not None
                    and (
                        type(score) not in (int, float)
                        or not -float("inf") < score < float("inf")
                    )
                )
            ):
                raise ContentError("ragflow_invalid_response", 503)
            if len(text) > 4000:
                raise ContentError("ragflow_response_too_large", 503)
            hits.append({"label": labels[document], "text": text, "score": score})
        return {"revision": asset.revision, "hits": hits}
