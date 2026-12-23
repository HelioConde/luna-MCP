"""LUNA 2.0 AI core: provider registry and policy-only routing.

This module is intentionally network-free. It defines the stable boundary between
Luna and future local/cloud model adapters without importing provider SDKs,
reading secrets, or activating any service.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, Sequence


class AIConfigurationError(ValueError):
    """Invalid provider or routing configuration."""


class AIRoutingError(RuntimeError):
    """No permitted provider can satisfy a request."""


@dataclass(frozen=True)
class ModelCapabilities:
    text: bool = True
    vision: bool = False
    tools: bool = False
    streaming: bool = False
    local: bool = False
    paid: bool = False


@dataclass(frozen=True)
class ModelOption:
    provider: str
    model: str
    capabilities: ModelCapabilities = field(default_factory=ModelCapabilities)
    priority: int = 100
    estimated_cost_per_million_tokens: float | None = None

    def __post_init__(self):
        if not self.provider or not self.model:
            raise AIConfigurationError("provider and model are required")
        if type(self.priority) is not int:
            raise AIConfigurationError("priority must be an integer")
        cost = self.estimated_cost_per_million_tokens
        if cost is not None and (type(cost) not in (int, float) or cost < 0):
            raise AIConfigurationError("estimated cost must be non-negative")


@dataclass(frozen=True)
class AIRequest:
    text: str
    needs_vision: bool = False
    needs_tools: bool = False
    needs_streaming: bool = False
    local_only: bool = False
    allow_paid: bool = False
    preferred_providers: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.text, str) or not self.text.strip():
            raise AIConfigurationError("request text is required")
        if not isinstance(self.preferred_providers, tuple):
            raise AIConfigurationError("preferred_providers must be a tuple")


@dataclass(frozen=True)
class AIResponse:
    text: str
    provider: str
    model: str


class AIProvider(Protocol):
    """Adapter contract. Implementations may be local or remote."""

    provider_id: str

    def list_models(self) -> Sequence[ModelOption]:
        ...

    def generate(self, request: AIRequest, model: str) -> AIResponse:
        ...


class ProviderRegistry:
    """Explicit provider registry. Never discovers or starts services implicitly."""

    def __init__(self) -> None:
        self._providers: dict[str, AIProvider] = {}

    def register(self, provider: AIProvider) -> None:
        provider_id = getattr(provider, "provider_id", None)
        if not isinstance(provider_id, str) or not provider_id:
            raise AIConfigurationError("provider_id is required")
        if provider_id in self._providers:
            raise AIConfigurationError("provider already registered")
        self._providers[provider_id] = provider

    def get(self, provider_id: str) -> AIProvider:
        try:
            return self._providers[provider_id]
        except KeyError as exc:
            raise AIConfigurationError("unknown provider") from exc

    def list_models(self) -> list[ModelOption]:
        models: list[ModelOption] = []
        for provider_id, provider in self._providers.items():
            for option in provider.list_models():
                if option.provider != provider_id:
                    raise AIConfigurationError("model provider does not match registry")
                models.append(option)
        return models


class ModelRouter:
    """Selects the safest capable model without silently escalating privacy/cost."""

    def __init__(self, registry: ProviderRegistry) -> None:
        self.registry = registry

    @staticmethod
    def _eligible(option: ModelOption, request: AIRequest) -> bool:
        caps = option.capabilities
        if request.needs_vision and not caps.vision:
            return False
        if request.needs_tools and not caps.tools:
            return False
        if request.needs_streaming and not caps.streaming:
            return False
        if request.local_only and not caps.local:
            return False
        if caps.paid and not request.allow_paid:
            return False
        return True

    @staticmethod
    def _score(option: ModelOption, request: AIRequest) -> tuple[int, int, int, float, str, str]:
        preferred_rank = (
            request.preferred_providers.index(option.provider)
            if option.provider in request.preferred_providers
            else len(request.preferred_providers)
        )
        local_rank = 0 if option.capabilities.local else 1
        paid_rank = 1 if option.capabilities.paid else 0
        cost = option.estimated_cost_per_million_tokens
        cost_rank = float("inf") if cost is None else float(cost)
        return (
            preferred_rank,
            local_rank,
            paid_rank,
            option.priority,
            cost_rank,
            option.provider + "/" + option.model,
        )

    def select(self, request: AIRequest) -> ModelOption:
        candidates = [m for m in self.registry.list_models() if self._eligible(m, request)]
        if not candidates:
            raise AIRoutingError("no permitted model satisfies the request")
        return min(candidates, key=lambda option: self._score(option, request))

    def generate(self, request: AIRequest) -> AIResponse:
        option = self.select(request)
        provider = self.registry.get(option.provider)
        response = provider.generate(request, option.model)
        if response.provider != option.provider or response.model != option.model:
            raise AIConfigurationError("provider returned an unexpected model identity")
        return response


class StaticProvider:
    """Synthetic provider for tests and offline diagnostics; never calls a model."""

    def __init__(self, provider_id: str, models: Sequence[ModelOption], reply: str = "ok") -> None:
        self.provider_id = provider_id
        self._models = tuple(models)
        self._reply = reply

    def list_models(self) -> Sequence[ModelOption]:
        return self._models

    def generate(self, request: AIRequest, model: str) -> AIResponse:
        if model not in {m.model for m in self._models}:
            raise AIConfigurationError("unknown model")
        return AIResponse(text=self._reply, provider=self.provider_id, model=model)
