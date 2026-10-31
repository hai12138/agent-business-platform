"""Source-derived candidate envelopes for a deliberately finite selected-rc2 subset.

These are predictions, never actual engine qualification. The selected engine trims,
calibrates, caches and may retry: a current measured transform receipt is independently
required before these candidates can become admitted envelopes. Unknown inputs fail
before I/O. The original bytes are retained unchanged; predicted parser normalization is explicit
and never reported as original-byte fidelity or retroactive request authorization.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Final, Literal

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content.domain import digest

from .domain import KnowledgeEngineError

SOURCE_COMMIT: Final = "ac29b4b29928ca65d3efca19b6cfae3f86069b81"
TRANSFORM_PROFILE: Final = "rc2-bounded-txt-markdown-blocks/1"
# The selected default GeneralChunker target is 512 cl100k tokens. For the finite
# grammar below, at most 512 UTF-8 bytes is a conservative byte-BPE upper bound;
# actual tokenizer assets/configuration and embedding trim state still need qualification.
MAX_PLAIN_BYTES = 512
_PLAIN = re.compile(
    r"[A-Za-z0-9\u3400-\u4dbf\u4e00-\u9fff]+"
    r"(?:[ ，。、；：！？,;!?][A-Za-z0-9\u3400-\u4dbf\u4e00-\u9fff ，。、；：！？,;!?]*)?"
)
_QUERY = re.compile(r"[A-Za-z0-9\u3400-\u4dbf\u4e00-\u9fff ?？]+")


@dataclass(frozen=True)
class CandidateManifest:
    purpose: Literal["document_processing", "query_embedding"]
    source_digest: str
    source_bytes: int
    filename: Literal["source.txt", "source.md"] | None
    inputs: tuple[tuple[str, ...], ...] = field(repr=False)
    original: bytes = field(repr=False)
    predicted_readback: tuple[str, ...] = field(repr=False)
    profile: Literal["rc2-bounded-txt-markdown-blocks/1"] = TRANSFORM_PROFILE
    source_commit: Literal["ac29b4b29928ca65d3efca19b6cfae3f86069b81"] = SOURCE_COMMIT

    @property
    def predicted_original_fidelity(self) -> bool:
        return "".join(self.predicted_readback).encode("utf-8") == self.original

    def digest(self) -> str:
        return digest(
            {
                "profile": self.profile,
                "source_commit": self.source_commit,
                "purpose": self.purpose,
                "source_digest": self.source_digest,
                "source_bytes": self.source_bytes,
                "filename": self.filename,
                "inputs": self.inputs,
                "predicted_readback": self.predicted_readback,
            }
        )


def derive_source_manifest(
    source: bytes,
    media_type: Literal["text/plain", "text/markdown"],
    expected_sha256: str,
) -> CandidateManifest:
    """One plain paragraph, optionally preceded by one canonical ATX heading.

    Permit one/two LF separators and one final LF, including CRLF input: predict
    those exact parser changes, never rewrite source. Reject tables, links, images,
    HTML, entities, code, inline markup, multi-paragraph and unknown large splits.
    The selected Markdown parser reconstructs '# title', trims paragraph edges and
    the chunker joins block boundaries with one LF. TXT preserves normalized LF.
    Filename embedding is a separate first request, including its extension.
    """
    if (
        type(source) is not bytes
        or not 1 <= len(source) <= MAX_PLAIN_BYTES
        or sha256(source).hexdigest() != expected_sha256
        or media_type not in ("text/plain", "text/markdown")
    ):
        raise KnowledgeEngineError("rc2_source_transform_unsupported")
    try:
        text = source.decode("utf-8", errors="strict")
    except UnicodeError:
        raise KnowledgeEngineError("rc2_source_transform_unsupported") from None
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    body = normalized[:-1] if normalized.endswith("\n") else normalized
    heading = None
    if body.startswith("#"):
        match = re.fullmatch(r"(#{1,6}) ([^\n]+)\n{1,2}([^\n]+)", body)
        if match is None or _PLAIN.fullmatch(match[2]) is None or match[2] != match[2].strip():
            raise KnowledgeEngineError("rc2_source_transform_unsupported")
        heading, paragraph = match[1] + " " + match[2], match[3]
    else:
        paragraph = body
    if _PLAIN.fullmatch(paragraph) is None or paragraph != paragraph.strip() or "  " in paragraph:
        raise KnowledgeEngineError("rc2_source_transform_unsupported")
    if media_type == "text/markdown":
        extracted = (heading + "\n" if heading is not None else "") + paragraph
    else:
        extracted = normalized
    filename: Literal["source.txt", "source.md"] = (
        "source.txt" if media_type == "text/plain" else "source.md"
    )
    return CandidateManifest(
        "document_processing",
        expected_sha256,
        len(source),
        filename,
        ((filename,), (extracted.strip(),)),
        source,
        (extracted,),
    )


def derive_query_manifest(query: str) -> CandidateManifest:
    """One exact short query with translation/keywords/rerank/LLM filters disabled.

    Retrieval.GetVector passes the unchanged query with Query=true, Dimension=0.
    The selected OpenAI-compatible VLLM driver does not add a query prefix. The
    model wrapper still has calibration/trimming: actual qualification is mandatory.
    """
    if (
        not isinstance(query, str)
        or _QUERY.fullmatch(query) is None
        or query != query.strip()
        or not query.strip(" ?？")
        or not 1 <= len(query.encode("utf-8")) <= MAX_PLAIN_BYTES
    ):
        raise KnowledgeEngineError("rc2_query_transform_unsupported")
    raw = query.encode("utf-8")
    return CandidateManifest(
        "query_embedding", sha256(raw).hexdigest(), len(raw), None, ((query,),), raw, (query,)
    )


def qualified_inputs(
    manifest: CandidateManifest,
    qualification: ExactConfigurationReference | None = None,
    validate_current: Callable[[CandidateManifest, ExactConfigurationReference], None]
    | None = None,
) -> tuple[tuple[str, ...], ...]:
    """Require trusted current receipt validation, bound to this exact prediction.

    Validation must prove the measured selected image/incarnation, pipeline/options,
    parser and tokenizer assets, no trim/calibration changes, cache/batch behavior,
    provider mapping, network/log controls and unchanged source. A synthetic test
    callback is not such evidence and must never be installed in actual composition.
    """
    if not isinstance(manifest, CandidateManifest):
        raise KnowledgeEngineError("rc2_transform_unqualified")
    if manifest.purpose == "document_processing":
        if (
            len(manifest.inputs) != 2
            or len(manifest.inputs[1]) != 1
            or manifest.filename not in ("source.txt", "source.md")
        ):
            raise KnowledgeEngineError("rc2_transform_unqualified")
        canonical = derive_source_manifest(
            manifest.original,
            "text/plain" if manifest.filename == "source.txt" else "text/markdown",
            manifest.source_digest,
        )
    elif (
        manifest.purpose == "query_embedding"
        and len(manifest.inputs) == 1
        and len(manifest.inputs[0]) == 1
    ):
        canonical = derive_query_manifest(manifest.inputs[0][0])
    else:
        raise KnowledgeEngineError("rc2_transform_unqualified")
    if manifest != canonical or qualification is None or validate_current is None:
        raise KnowledgeEngineError("rc2_transform_unqualified")
    qualification = ExactConfigurationReference.model_validate(qualification.model_dump())
    validate_current(manifest, qualification)
    return manifest.inputs
