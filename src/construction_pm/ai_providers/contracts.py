"""Value objects shared by every provider adapter (mission 63841).

Frozen dataclasses only; no network, no environment reads. Field names mirror
the OpenAI chat-completions vocabulary because both initial providers
(MiniMax, Xiaomi MiMo) publish OpenAI-compatible endpoints, while
provider-specific fields (``reasoning_content``, ``thinking``) stay reachable
through explicit slots so history can be replayed exactly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Mapping, Optional, Sequence, Tuple

EMPTY_MAPPING: Mapping[str, object] = MappingProxyType({})


class AuthStyle(str, Enum):
    """Credential placement, as documented per provider."""

    BEARER = "bearer"
    API_KEY_HEADER = "api-key-header"


class ErrorKind(str, Enum):
    AUTH = "auth"
    RATE_LIMIT = "rate_limit"
    TIMEOUT = "timeout"
    NETWORK = "network"
    INVALID_RESPONSE = "invalid_response"
    SERVER = "server"
    CONFIGURATION = "configuration"
    CANCELLED = "cancelled"
    # Mission 63844: HTTP 402 (payment required / exhausted balance) is its own
    # class so an unfunded account is reported honestly instead of as a
    # generic refusal, and no retry loop can mistake it for transient.
    INSUFFICIENT_FUNDS = "insufficient_funds"


@dataclass(frozen=True)
class ProviderError(Exception):
    """Classified provider failure that is safe to show and to log.

    ``safe_summary`` must never contain request headers, credential material,
    or raw response bodies.
    """

    kind: ErrorKind
    status_code: Optional[int]
    safe_summary: str
    retryable: bool

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.kind.value}({self.status_code}): {self.safe_summary}"


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: str  # raw JSON string exactly as the model emitted it


@dataclass(frozen=True)
class ChatMessage:
    """One history entry. Provider adapters serialize/deserialize their own
    wire shape from this; ``reasoning_content`` is preserved verbatim so a
    multi-step tool conversation can be replayed per provider guidance.
    """

    role: str  # developer|system|user|assistant|tool
    content: str = ""
    tool_calls: Tuple[ToolCall, ...] = ()
    tool_call_id: str = ""
    reasoning_content: Optional[str] = None
    name: str = ""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: Mapping[str, object]

    def __post_init__(self) -> None:
        if not self.name or len(self.name) > 64:
            raise ValueError("tool name must be 1..64 characters")
        if any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in self.name):
            raise ValueError("tool name has characters outside the provider-safe set")
        object.__setattr__(self, "input_schema", MappingProxyType(dict(self.input_schema or EMPTY_MAPPING)))


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int = 0
    cached_tokens: int = 0

    @property
    def is_empty(self) -> bool:
        return not (self.prompt_tokens or self.completion_tokens or self.total_tokens)


@dataclass(frozen=True)
class ChatOutcome:
    text: str
    tool_calls: Tuple[ToolCall, ...]
    finish_reason: str
    usage: Usage
    provider_id: str
    model_id: str
    reasoning_content: Optional[str] = None

    @property
    def wants_tools(self) -> bool:
        return bool(self.tool_calls)


@dataclass(frozen=True)
class ThinkingSpec:
    """Normalized thinking intent; adapters map it to their own fields and
    must raise ProviderError(CONFIGURATION) when a model cannot honour it."""

    mode: str = "auto"  # auto|on|off
    effort: Optional[str] = None  # low|medium|high|max (provider-depending)


@dataclass(frozen=True)
class ModelCapabilities:
    streaming: bool = False
    tool_calling: bool = False
    structured_output: bool = False  # response_format json_object support
    reasoning: bool = False
    reasoning_toggleable: bool = False  # False means thinking cannot be switched off
    multimodal_input: bool = False


@dataclass(frozen=True)
class ModelProfile:
    model_id: str  # exact wire id, never the display name
    display_name: str
    context_limit: int
    output_limit: int
    capabilities: ModelCapabilities
    default_thinking: ThinkingSpec = field(default=ThinkingSpec())
    supports_reasoning_effort: bool = False
    notes: str = ""

    def __post_init__(self) -> None:
        if self.context_limit <= 0 or self.output_limit <= 0:
            raise ValueError("model limits must be positive")


@dataclass(frozen=True)
class ProviderProfile:
    provider_id: str
    display_name: str
    base_url: str  # without trailing slash; e.g. https://api.minimax.io/v1
    auth_styles: Tuple[AuthStyle, ...]
    default_auth_style: AuthStyle
    api_key_env: str  # NAME of the environment variable, never a value
    base_url_env: str
    models: Tuple[ModelProfile, ...]
    timeout_seconds: float = 30.0
    enabled_env: str = ""  # optional explicit on/off switch name

    def __post_init__(self) -> None:
        if not self.base_url.startswith("https://"):
            raise ValueError("provider endpoints must use https")
        if self.default_auth_style not in self.auth_styles:
            raise ValueError("default auth style must be a supported style")

    def model(self, model_id: str) -> Optional[ModelProfile]:
        for candidate in self.models:
            if candidate.model_id == model_id:
                return candidate
        return None


@dataclass(frozen=True)
class ChatRequest:
    messages: Tuple[ChatMessage, ...]
    tools: Tuple[ToolSpec, ...] = ()
    thinking: ThinkingSpec = ThinkingSpec()
    stream: bool = False
    max_output_tokens: Optional[int] = None
    temperature: Optional[float] = None
    top_p: Optional[float] = None
    response_json: bool = False


def iter_profiles(providers: Sequence[ProviderProfile]) -> Sequence[Tuple[ProviderProfile, ModelProfile]]:
    return [(p, m) for p in providers for m in p.models]
