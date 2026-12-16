"""A3 operator admission, not a provider registry, default, grant or commercial approval."""

import ipaddress
from collections.abc import Iterable
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import AwareDatetime, ConfigDict, Field, ValidationError, model_validator

from agent_platform_api.business.domain import Definition, ResourceReference

ANALYST_EXECUTION_PROFILE = "business-analyst-max/1"
# CR-ANALYST-CHAT-ROUTING-20261215: one light call before the analysis decides "reply" or "analyze".
# Same analyst context, platform pool and egress/approval governance; no max reasoning.
ANALYST_CHAT_ROUTE_EXECUTION_PROFILE = "analyst-chat-route/1"
ANALYST_CHAT_ROUTE_TIMEOUT_SECONDS = 30
ANALYST_CHAT_ROUTE_MAX_INPUT_BYTES = 131072
ANALYST_CHAT_ROUTE_MAX_OUTPUT_BYTES = 16384
ANALYST_CHAT_ROUTE_MAX_TOKENS = 600
ReasoningMode = Literal[
    "deepseek", "qwen", "openai_effort", "glm", "vllm_template", "ollama_think", "none"
]
# The vendor's highest reasoning setting, sent only for the business analyst and connection tests.
REASONING_WIRE_PARAMETERS: dict[str, dict[str, object]] = {
    "deepseek": {"thinking": {"type": "enabled"}},
    "qwen": {"enable_thinking": True},
    "openai_effort": {"reasoning_effort": "high"},
    "glm": {"thinking": {"type": "enabled"}},
    "vllm_template": {"chat_template_kwargs": {"enable_thinking": True}},
    "ollama_think": {"think": True},
    "none": {},
}
# CR-DEMO-19-ANALYST-OUTPUT-001: new admissions use the raised bound; stored ones stay verifiable.
ANALYST_MAX_TOKENS = 65536
ANALYST_HISTORICAL_MAX_TOKENS = 32768
# CR-S6-AGENT-INTENT-REAL-001: bounded TEST intent classification, never Business modeling.
AGENT_INTENT_EXECUTION_PROFILE = "agent-intent-classification/1"
AGENT_INTENT_TIMEOUT_SECONDS = 60
AGENT_INTENT_MAX_INPUT_BYTES = 131072
AGENT_INTENT_MAX_OUTPUT_BYTES = 65536
AGENT_INTENT_MAX_TOKENS = 1024
# CR-PLATFORM-SIMPLIFY-001 5d-2: one bounded TEST routing-case generation (business_modeling).
ROUTING_CASE_EXECUTION_PROFILE = "routing-case-generation/1"
ROUTING_CASE_TIMEOUT_SECONDS = 300
ROUTING_CASE_MAX_INPUT_BYTES = 131072
ROUTING_CASE_MAX_OUTPUT_BYTES = 65536
ROUTING_CASE_MAX_TOKENS = 8192
# CR-PLATFORM-SIMPLIFY-001 5f-2: one bounded TEST agent-instruction repair (business_modeling).
INSTRUCTION_REPAIR_EXECUTION_PROFILE = "agent-instruction-repair/1"
INSTRUCTION_REPAIR_TIMEOUT_SECONDS = 300
INSTRUCTION_REPAIR_MAX_INPUT_BYTES = 131072
INSTRUCTION_REPAIR_MAX_OUTPUT_BYTES = 65536
INSTRUCTION_REPAIR_MAX_TOKENS = 8192
# Stage C2b: analytics model tool choice and drafting (business_modeling, JSON reply).
ANALYTICS_MODEL_EXECUTION_PROFILE = "analytics-model/1"
ANALYTICS_MODEL_TIMEOUT_SECONDS = 300
ANALYTICS_MODEL_MAX_INPUT_BYTES = 131072
ANALYTICS_MODEL_MAX_OUTPUT_BYTES = 65536
DATASET_ANALYSIS_EXECUTION_PROFILE = "dataset-analysis/1"
DATASET_ANALYSIS_TIMEOUT_SECONDS = 300
DATASET_ANALYSIS_MAX_INPUT_BYTES = 131072
DATASET_ANALYSIS_MAX_OUTPUT_BYTES = 65536
DATAQA_MODEL_EXECUTION_PROFILE = "dataqa-model/1"
DATAQA_MODEL_TIMEOUT_SECONDS = 300
DATAQA_MODEL_MAX_INPUT_BYTES = 131072
DATAQA_MODEL_MAX_OUTPUT_BYTES = 65536
# CR-PLATFORM-SIMPLIFY-001 5g: one bounded TEST routing failure diagnosis (business_modeling).
AGENT_SESSION_EXECUTION_PROFILE = "agent-session/1"
AGENT_SESSION_TIMEOUT_SECONDS = 300
AGENT_SESSION_MAX_INPUT_BYTES = 1048576
AGENT_SESSION_LEGACY_MAX_OUTPUT_BYTES = 262144
AGENT_SESSION_MAX_OUTPUT_BYTES = 4198400  # base64 of 3 MiB raw SSE plus the JSON envelope
AGENT_SESSION_MAX_TOKENS = 8192
FAILURE_DIAGNOSIS_EXECUTION_PROFILE = "routing-failure-diagnosis/1"
FAILURE_DIAGNOSIS_TIMEOUT_SECONDS = 300
FAILURE_DIAGNOSIS_MAX_INPUT_BYTES = 262144
FAILURE_DIAGNOSIS_MAX_OUTPUT_BYTES = 131072
FAILURE_DIAGNOSIS_MAX_TOKENS = 8192


class ProviderBoundaryError(Exception):
    """Only bounded technical codes cross this boundary; never provider exception text."""

    def __init__(self, code: str, *, outcome_unknown: bool = False) -> None:
        self.code, self.outcome_unknown = code, outcome_unknown
        super().__init__(code)


class RealProviderEvidence(Definition):
    evidence_kind: Literal["real_provider"] = "real_provider"
    environment: Literal["TEST"] = "TEST"
    pool: Literal["agent_runtime", "platform_ai"]
    task: Literal["intent_classification", "business_modeling"]
    provider: ResourceReference
    model: ResourceReference
    policy: ResourceReference
    destination: ResourceReference
    credential_reference: ResourceReference
    egress_classification: str = Field(min_length=1, max_length=200)
    approval: ResourceReference

    @model_validator(mode="after")
    def exact_scope(self) -> Self:
        if (self.pool, self.task) not in (
            ("agent_runtime", "intent_classification"),
            ("platform_ai", "business_modeling"),
        ):
            raise ValueError("provider_scope_mismatch")
        for reference in (
            self.provider,
            self.model,
            self.policy,
            self.destination,
            self.credential_reference,
            self.approval,
        ):
            if reference.version.lower() in ("latest", "current") or any(
                mark in reference.version for mark in ("*", "?")
            ):
                raise ValueError("exact_provider_reference_required")
        return self


DASHSCOPE_COMPATIBLE_ROOT = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DASHSCOPE_COMPATIBLE_PATHS = (
    "/compatible-mode/v1",
    "/compatible-mode/v1/chat/completions",
    "/compatible-mode/v1/embeddings",
    "/compatible-mode/v1/reranks",
)


def dashscope_compatible_endpoint(value: str) -> bool:
    target = urlsplit(value)
    return (
        target.scheme == "https"
        and target.hostname == "dashscope.aliyuncs.com"
        and target.port is None
        and target.username is None
        and target.password is None
        and not target.query
        and not target.fragment
        and target.path.rstrip("/") in DASHSCOPE_COMPATIBLE_PATHS
    )


def dashscope_operation_endpoint(saved: str, model_type: str) -> str:
    path = urlsplit(saved).path.rstrip("/")
    if path != "/compatible-mode/v1":
        return "https://dashscope.aliyuncs.com" + path
    suffix = {"Embedding": "/embeddings", "Reranker": "/reranks"}.get(
        model_type, "/chat/completions"
    )
    return DASHSCOPE_COMPATIBLE_ROOT + suffix


OPENAI_COMPATIBLE_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")

# ---- where a model endpoint may point (one policy for every check) -------------------------------
_PRIVATE_NETWORKS = tuple(
    ipaddress.ip_network(value)
    for value in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7")
)
ROUTE_TABLE = "/proc/net/route"


def connected_networks(
    route_table: str | None = None,
) -> tuple[ipaddress.IPv4Network, ...]:
    """The container's own directly connected IPv4 subnets (the Docker networks it is attached to),
    read from the route table; none where there is no such table (macOS, tests)."""
    try:
        with open(route_table or ROUTE_TABLE, encoding="ascii") as handle:
            rows = handle.read().splitlines()[1:]
    except OSError:
        return ()
    found: list[ipaddress.IPv4Network] = []
    for row in rows:
        fields = row.split()
        if len(fields) < 8 or int(fields[3], 16) & 0x2 or int(fields[2], 16) != 0:
            continue  # only up routes without a gateway are directly connected
        network = int(fields[1], 16).to_bytes(4, "little")
        mask = int(fields[7], 16).to_bytes(4, "little")
        if mask == b"\x00\x00\x00\x00":
            continue
        try:
            found.append(
                ipaddress.IPv4Network(
                    (ipaddress.IPv4Address(network), str(ipaddress.IPv4Address(mask))), strict=False
                )
            )
        except ValueError:
            continue
    return tuple(found)


def model_address_allowed(
    address: str,
    location: str,
    *,
    connected: tuple[ipaddress.IPv4Network, ...] | None = None,
) -> bool:
    """`cloud`: a public address. `local`: loopback or a private range (10/8, 172.16/12, 192.168/16,
    100.64/10, fc00::/7). Never: link-local (incl. cloud metadata), multicast, unspecified,
    reserved, or an address on the platform container's own Docker networks."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if ip.is_loopback:
        return location == "local"
    if ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return False
    if location == "cloud":
        return ip.is_global
    if location != "local":
        return False
    networks = connected_networks() if connected is None else connected
    if isinstance(ip, ipaddress.IPv4Address) and any(ip in network for network in networks):
        return False
    return ip.is_loopback or any(ip in network for network in _PRIVATE_NETWORKS)


def model_addresses_allowed(
    addresses: Iterable[str],
    location: str,
    *,
    connected: tuple[ipaddress.IPv4Network, ...] | None = None,
) -> bool:
    """Every resolved address must pass: a public and a private answer together are refused."""
    found = tuple(addresses)
    return bool(found) and all(
        model_address_allowed(value, location, connected=connected) for value in found
    )


def model_scheme_allowed(scheme: str, location: str, plaintext_public: bool = False) -> bool:
    """`cloud`: https (plain http only for a model whose owner accepted the risk). `local`: http or
    https."""
    return scheme == "https" or (
        scheme == "http" and (location == "local" or (plaintext_public and location == "cloud"))
    )


def model_destination_location(
    scheme: str, addresses: Iterable[str], plaintext_public: bool = False
) -> str | None:
    """`cloud` or `local` when the scheme and every resolved address fit one location, else None."""
    found = tuple(addresses)
    for location in ("cloud", "local"):
        if model_scheme_allowed(scheme, location, plaintext_public) and model_addresses_allowed(
            found, location
        ):
            return location
    return None


def chat_operation_endpoint(saved: str, protocol: str) -> str:
    """The URL a chat step goes to. DeepSeek is unchanged; an OpenAI-compatible root (`.../v1`)
    gets `/chat/completions`; a saved full `.../chat/completions` is not doubled."""
    if protocol != "openai-compatible/1" or urlsplit(saved).path.rstrip("/").endswith(
        "/chat/completions"
    ):
        return saved
    return openai_operation_endpoint(saved, "Chat")


def embedding_operation_endpoint(saved: str) -> str:
    """The URL an embedding call goes to: a saved root (`.../v1`) gets `/embeddings`; DashScope
    roots use their own path; a saved full `.../embeddings` URL is unchanged."""
    if urlsplit(saved).path.rstrip("/").endswith("/embeddings"):
        return saved
    if dashscope_compatible_endpoint(saved):
        return dashscope_operation_endpoint(saved, "Embedding")
    return saved.rstrip("/") + OPENAI_OPERATION_PATHS["Embedding"]


def model_literal_host_allowed(hostname: str, location: str) -> bool:
    """A numeric host in an endpoint is checked as it stands; a name is checked at resolution."""
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        return True
    return model_address_allowed(hostname, location)


OPENAI_OPERATION_PATHS = {
    "Chat": "/chat/completions",
    "Embedding": "/embeddings",
    "Reranker": "/rerank",
}


def openai_compatible_endpoint(value: str) -> bool:
    """Root address only: https any host, or http (a `local` model; the addresses are checked)."""
    try:
        target = urlsplit(value)
    except ValueError:
        return False
    if (
        target.username is not None
        or target.password is not None
        or target.query
        or target.fragment
        or any(ord(character) <= 32 for character in value)
    ):
        return False
    try:
        port = target.port
    except ValueError:
        return False
    if port is not None and not 1 <= port <= 65535:
        return False
    if target.scheme == "https" and target.hostname:
        return True
    return target.scheme == "http" and bool(target.hostname)


def openai_compatible_local_http(value: str) -> bool:
    """True when the stored root is plain http; loopback-only by endpoint rules."""
    try:
        return urlsplit(value).scheme == "http"
    except ValueError:
        return False


def openai_operation_endpoint(saved: str, model_type: str) -> str:
    """Operation URL = stored root + the model type's fixed path."""
    root = saved.rstrip("/")
    return root + OPENAI_OPERATION_PATHS[model_type]


class DashScopeEmbeddingOptions(Definition):
    """Price ceiling for any Bailian compatible-mode model. The registry supplies the model id."""

    dimensions: int | None = Field(
        default=None, ge=1, le=65536, strict=True, exclude_if=lambda value: value is None
    )
    input_minor_units_per_million: int = Field(ge=0, le=1000000000, strict=True)
    price_reference: ResourceReference
    price_valid_until: AwareDatetime

    @model_validator(mode="after")
    def exact_price(self) -> Self:
        version = self.price_reference.version
        if version.lower() in ("latest", "current") or any(mark in version for mark in ("*", "?")):
            raise ValueError("exact_provider_price_reference_required")
        return self


class DeepSeekChatOptions(Definition):
    """Explicit operator ceilings; no tariff, budget or credential defaults."""

    model: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
    max_tokens: int | None = Field(
        default=None, gt=0, le=393216, strict=True, exclude_if=lambda value: value is None
    )
    input_minor_units_per_million: int = Field(ge=0, le=1000000000, strict=True)
    output_minor_units_per_million: int = Field(ge=0, le=1000000000, strict=True)
    price_reference: ResourceReference
    price_valid_until: AwareDatetime

    @model_validator(mode="after")
    def exact_price(self) -> Self:
        version = self.price_reference.version
        if version.lower() in ("latest", "current") or any(mark in version for mark in ("*", "?")):
            raise ValueError("exact_provider_price_reference_required")
        return self


class OpenAICompatibleOptions(Definition):
    """Explicit operator ceilings for the generic OpenAI-compatible wire."""

    model_type: Literal["Chat", "Embedding", "Reranker"]
    model: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")
    max_tokens: int | None = Field(
        default=None, gt=0, le=393216, strict=True, exclude_if=lambda value: value is None
    )
    input_minor_units_per_million: int = Field(ge=0, le=1000000000, strict=True)
    output_minor_units_per_million: int | None = Field(
        default=None, ge=0, le=1000000000, strict=True
    )
    price_reference: ResourceReference
    price_valid_until: AwareDatetime
    json_mode: bool = True
    # The declared vector size of an Embedding model (checked against the provider's answer).
    dimensions: int | None = Field(
        default=None, ge=1, le=65536, strict=True, exclude_if=lambda value: value is None
    )
    # Part of the admitted configuration: a changed setting is a new registry revision.
    reasoning: ReasoningMode | None = Field(default=None, exclude_if=lambda value: value is None)
    # The owner accepted that a public plain-http address carries the key and content in clear text.
    allow_plaintext_public_http: bool = Field(default=False, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def exact_fields(self) -> Self:
        if self.reasoning is not None and self.model_type != "Chat":
            raise ValueError("openai_compatible_options_invalid")
        if self.dimensions is not None and self.model_type != "Embedding":
            raise ValueError("openai_compatible_options_invalid")
        if self.model_type == "Chat":
            if self.output_minor_units_per_million is None:
                raise ValueError("openai_compatible_chat_options_incomplete")
        elif (
            self.max_tokens is not None
            or self.output_minor_units_per_million is not None
            or not self.json_mode
        ):
            raise ValueError("openai_compatible_options_invalid")
        version = self.price_reference.version
        if version.lower() in ("latest", "current") or any(mark in version for mark in ("*", "?")):
            raise ValueError("exact_provider_price_reference_required")
        return self


def chat_options(
    configuration: "ProviderOperatorConfiguration",
) -> DeepSeekChatOptions | OpenAICompatibleOptions | None:
    """Chat wire options whichever protocol carries them; None for non-Chat."""
    if configuration.protocol == "deepseek-chat/1":
        return configuration.deepseek
    if configuration.protocol == "openai-compatible/1":
        options = configuration.openai_compatible
        if options is not None and options.model_type == "Chat":
            return options
    return None


class ProviderOperatorConfiguration(Definition):
    """Explicit trusted input only; no env lookup or HTTP request can create approval.

    The wire identifier describes the bounded seam that can be contract-tested.
    Its presence does not select or approve a commercial provider or endpoint.
    """

    model_config = ConfigDict(str_strip_whitespace=False)

    evidence: RealProviderEvidence
    protocol: Literal[
        "s5-structured-json/1",
        "deepseek-chat/1",
        "dashscope-compatible/1",
        "openai-compatible/1",
    ]
    deepseek: DeepSeekChatOptions | None = None
    openai_compatible: OpenAICompatibleOptions | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    embedding: DashScopeEmbeddingOptions | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    execution_profile: (
        Literal[
            "business-analyst-max/1",
            "analyst-chat-route/1",
            "agent-intent-classification/1",
            "routing-case-generation/1",
            "agent-instruction-repair/1",
            "analytics-model/1",
            "dataset-analysis/1",
            "dataqa-model/1",
            "routing-failure-diagnosis/1",
            "agent-session/1",
        ]
        | None
    ) = Field(default=None, exclude_if=lambda value: value is None)
    endpoint: str = Field(min_length=1, max_length=2048, repr=False)
    budget_reference: ResourceReference
    currency: str = Field(pattern="^[A-Z]{3}$")
    max_cost_minor_units: int = Field(gt=0, le=1000000, strict=True)
    max_input_bytes: int = Field(gt=0, le=1048576, strict=True)
    max_output_bytes: int = Field(gt=0, le=4198400, strict=True)
    timeout_seconds: int = Field(gt=0, le=600, strict=True)
    allowed_context: Literal[
        "agent-context/1",
        "analyst-context/1",
        "embedding-probe/1",
        "routing-case-context/1",
        "instruction-repair-context/1",
        "analytics-model-context/1",
        "dataset-analysis-context/1",
        "dataqa-model-context/1",
        "failure-diagnosis-context/1",
        "agent-session-context/1",
    ]

    @model_validator(mode="after")
    def closed_destination(self) -> Self:
        chat = chat_options(self)
        if self.execution_profile is None:
            if self.timeout_seconds > 600:
                raise ValueError("provider_timeout_limit_invalid")
        elif self.execution_profile == ANALYST_CHAT_ROUTE_EXECUTION_PROFILE:
            if (
                self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
                or self.evidence.pool != "platform_ai"
                or self.evidence.task != "business_modeling"
                or self.allowed_context != "analyst-context/1"
                or self.timeout_seconds > ANALYST_CHAT_ROUTE_TIMEOUT_SECONDS
                or self.max_input_bytes != ANALYST_CHAT_ROUTE_MAX_INPUT_BYTES
                or self.max_output_bytes != ANALYST_CHAT_ROUTE_MAX_OUTPUT_BYTES
                or chat is None
            ):
                raise ValueError("analyst_chat_route_execution_profile_invalid")
        elif self.execution_profile == AGENT_INTENT_EXECUTION_PROFILE:
            if (
                self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
                or self.evidence.pool != "agent_runtime"
                or self.evidence.task != "intent_classification"
                or self.allowed_context != "agent-context/1"
                or self.timeout_seconds > AGENT_INTENT_TIMEOUT_SECONDS
                or self.max_input_bytes != AGENT_INTENT_MAX_INPUT_BYTES
                or self.max_output_bytes != AGENT_INTENT_MAX_OUTPUT_BYTES
                or chat is None
            ):
                raise ValueError("agent_intent_execution_profile_invalid")
        elif self.execution_profile == AGENT_SESSION_EXECUTION_PROFILE:
            if (
                self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
                or self.evidence.pool != "agent_runtime"
                or self.evidence.task != "intent_classification"
                or self.allowed_context != "agent-session-context/1"
                or self.timeout_seconds > AGENT_SESSION_TIMEOUT_SECONDS
                or self.max_input_bytes != AGENT_SESSION_MAX_INPUT_BYTES
                or self.max_output_bytes
                not in (AGENT_SESSION_MAX_OUTPUT_BYTES, AGENT_SESSION_LEGACY_MAX_OUTPUT_BYTES)
                or chat is None
            ):
                raise ValueError("agent_session_execution_profile_invalid")
        elif self.execution_profile == ROUTING_CASE_EXECUTION_PROFILE:
            if (
                self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
                or self.evidence.pool != "platform_ai"
                or self.evidence.task != "business_modeling"
                or self.allowed_context != "routing-case-context/1"
                or self.timeout_seconds > ROUTING_CASE_TIMEOUT_SECONDS
                or self.max_input_bytes != ROUTING_CASE_MAX_INPUT_BYTES
                or self.max_output_bytes != ROUTING_CASE_MAX_OUTPUT_BYTES
                or chat is None
            ):
                raise ValueError("routing_case_execution_profile_invalid")
        elif self.execution_profile == INSTRUCTION_REPAIR_EXECUTION_PROFILE:
            if (
                self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
                or self.evidence.pool != "platform_ai"
                or self.evidence.task != "business_modeling"
                or self.allowed_context != "instruction-repair-context/1"
                or self.timeout_seconds > INSTRUCTION_REPAIR_TIMEOUT_SECONDS
                or self.max_input_bytes != INSTRUCTION_REPAIR_MAX_INPUT_BYTES
                or self.max_output_bytes != INSTRUCTION_REPAIR_MAX_OUTPUT_BYTES
                or chat is None
            ):
                raise ValueError("instruction_repair_execution_profile_invalid")
        elif self.execution_profile == ANALYTICS_MODEL_EXECUTION_PROFILE:
            if (
                self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
                or self.evidence.pool != "platform_ai"
                or self.evidence.task != "business_modeling"
                or self.allowed_context != "analytics-model-context/1"
                or self.timeout_seconds > ANALYTICS_MODEL_TIMEOUT_SECONDS
                or self.max_input_bytes != ANALYTICS_MODEL_MAX_INPUT_BYTES
                or self.max_output_bytes != ANALYTICS_MODEL_MAX_OUTPUT_BYTES
                or chat is None
            ):
                raise ValueError("analytics_model_execution_profile_invalid")
        elif self.execution_profile == DATASET_ANALYSIS_EXECUTION_PROFILE:
            if (
                self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
                or self.evidence.pool != "platform_ai"
                or self.evidence.task != "business_modeling"
                or self.allowed_context != "dataset-analysis-context/1"
                or self.timeout_seconds > DATASET_ANALYSIS_TIMEOUT_SECONDS
                or self.max_input_bytes != DATASET_ANALYSIS_MAX_INPUT_BYTES
                or self.max_output_bytes != DATASET_ANALYSIS_MAX_OUTPUT_BYTES
                or chat is None
            ):
                raise ValueError("dataset_analysis_execution_profile_invalid")
        elif self.execution_profile == DATAQA_MODEL_EXECUTION_PROFILE:
            if (
                self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
                or self.evidence.pool != "platform_ai"
                or self.evidence.task != "business_modeling"
                or self.allowed_context != "dataqa-model-context/1"
                or self.timeout_seconds > DATAQA_MODEL_TIMEOUT_SECONDS
                or self.max_input_bytes != DATAQA_MODEL_MAX_INPUT_BYTES
                or self.max_output_bytes != DATAQA_MODEL_MAX_OUTPUT_BYTES
                or chat is None
            ):
                raise ValueError("dataqa_model_execution_profile_invalid")
        elif self.execution_profile == FAILURE_DIAGNOSIS_EXECUTION_PROFILE:
            if (
                self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
                or self.evidence.pool != "platform_ai"
                or self.evidence.task != "business_modeling"
                or self.allowed_context != "failure-diagnosis-context/1"
                or self.timeout_seconds > FAILURE_DIAGNOSIS_TIMEOUT_SECONDS
                or self.max_input_bytes != FAILURE_DIAGNOSIS_MAX_INPUT_BYTES
                or self.max_output_bytes != FAILURE_DIAGNOSIS_MAX_OUTPUT_BYTES
                or chat is None
            ):
                raise ValueError("failure_diagnosis_execution_profile_invalid")
        elif (
            self.protocol not in ("deepseek-chat/1", "openai-compatible/1")
            or self.evidence.pool != "platform_ai"
            or self.evidence.task != "business_modeling"
            or self.allowed_context != "analyst-context/1"
            or self.timeout_seconds != 600
            or self.max_input_bytes != 131072
            or self.max_output_bytes != 262144
            or chat is None
        ):
            raise ValueError("analyst_execution_profile_invalid")
        if self.protocol == "deepseek-chat/1":
            if (
                self.deepseek is None
                or self.openai_compatible is not None
                or self.embedding is not None
                or self.endpoint != "https://api.deepseek.com/chat/completions"
            ):
                raise ValueError("deepseek_configuration_invalid")
        elif self.protocol == "dashscope-compatible/1":
            if (
                self.embedding is None
                or self.deepseek is not None
                or self.openai_compatible is not None
                or self.execution_profile is not None
                or self.allowed_context != "embedding-probe/1"
                or not dashscope_compatible_endpoint(self.endpoint)
            ):
                raise ValueError("dashscope_embedding_configuration_invalid")
        elif self.protocol == "openai-compatible/1":
            if (
                self.openai_compatible is None
                or self.deepseek is not None
                or self.embedding is not None
                or not openai_compatible_endpoint(self.endpoint)
            ):
                raise ValueError("openai_compatible_configuration_invalid")
        elif (
            self.deepseek is not None
            or self.openai_compatible is not None
            or self.embedding is not None
        ):
            raise ValueError("deepseek_configuration_invalid")
        try:
            target = urlsplit(self.endpoint)
            port = target.port
        except ValueError:
            raise ValueError("provider_destination_invalid") from None
        local_http = (
            self.protocol == "openai-compatible/1"
            and target.scheme == "http"
            and bool(target.hostname)
            and model_literal_host_allowed(target.hostname or "", "local")
        )
        plaintext_public = (
            self.protocol == "openai-compatible/1"
            and self.openai_compatible is not None
            and self.openai_compatible.allow_plaintext_public_http
            and target.scheme == "http"
            and bool(target.hostname)
            and model_literal_host_allowed(target.hostname or "", "cloud")
        )
        if (
            (target.scheme != "https" and not local_http and not plaintext_public)
            or not target.hostname
            or target.username is not None
            or target.password is not None
            or target.query
            or target.fragment
            or any(ord(character) <= 32 for character in self.endpoint)
            or (port is not None and not 1 <= port <= 65535)
        ):
            raise ValueError("provider_destination_invalid")
        if self.protocol == "dashscope-compatible/1" or (
            self.protocol == "openai-compatible/1"
            and self.openai_compatible is not None
            and self.openai_compatible.model_type != "Chat"
        ):
            expected = "embedding-probe/1"
        elif self.execution_profile == ROUTING_CASE_EXECUTION_PROFILE:
            expected = "routing-case-context/1"
        elif self.execution_profile == INSTRUCTION_REPAIR_EXECUTION_PROFILE:
            expected = "instruction-repair-context/1"
        elif self.execution_profile == ANALYTICS_MODEL_EXECUTION_PROFILE:
            expected = "analytics-model-context/1"
        elif self.execution_profile == DATASET_ANALYSIS_EXECUTION_PROFILE:
            expected = "dataset-analysis-context/1"
        elif self.execution_profile == DATAQA_MODEL_EXECUTION_PROFILE:
            expected = "dataqa-model-context/1"
        elif self.execution_profile == FAILURE_DIAGNOSIS_EXECUTION_PROFILE:
            expected = "failure-diagnosis-context/1"
        elif self.execution_profile == AGENT_SESSION_EXECUTION_PROFILE:
            expected = "agent-session-context/1"
        elif self.evidence.pool == "agent_runtime":
            expected = "agent-context/1"
        else:
            expected = "analyst-context/1"
        if self.allowed_context != expected:
            raise ValueError("provider_egress_scope_mismatch")
        if self.budget_reference.version.lower() in ("latest", "current") or any(
            mark in self.budget_reference.version for mark in ("*", "?")
        ):
            raise ValueError("exact_provider_budget_reference_required")
        return self


def require_provider_configuration(
    configured: ProviderOperatorConfiguration | None,
    *,
    evidence: RealProviderEvidence,
    context_kind: str,
    input_bytes: int,
) -> ProviderOperatorConfiguration:
    """Validate before resolving credentials or constructing any network connection."""
    if configured is None:
        raise ProviderBoundaryError("provider_configuration_unavailable")
    try:
        configured = ProviderOperatorConfiguration.model_validate(configured.model_dump())
        evidence = RealProviderEvidence.model_validate(evidence.model_dump())
    except ValidationError:
        raise ProviderBoundaryError("provider_configuration_invalid") from None
    if configured.evidence != evidence:
        raise ProviderBoundaryError("provider_identity_or_policy_mismatch")
    if configured.allowed_context != context_kind:
        raise ProviderBoundaryError("provider_egress_scope_mismatch")
    if input_bytes < 1 or input_bytes > configured.max_input_bytes:
        raise ProviderBoundaryError("provider_input_limit_exceeded")
    return configured
