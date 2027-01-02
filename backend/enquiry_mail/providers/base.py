"""What every AI provider offers, and the errors it may raise."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Attachment:
    name: str
    mime_type: str
    data_b64: str = field(repr=False)


@dataclass
class Request:
    system: str = field(repr=False)
    prompt: str = field(repr=False)
    schema: dict = field(repr=False)
    attachments: list[Attachment] = field(default_factory=list, repr=False)


@dataclass
class Result:
    text: str = field(repr=False)
    input_tokens: int = 0
    output_tokens: int = 0


class ProviderError(Exception):
    """A failed AI call. The message is safe to show and log: it never holds email text or keys."""

    def __init__(self, kind: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.kind, self.message, self.retryable = kind, message, retryable


class Provider(Protocol):
    name: str
    model: str

    def complete(self, request: Request) -> Result: ...


@dataclass(frozen=True)
class Model:
    """Identifiers and prices read from the providers' own pages on 2 January 2027."""
    id: str
    provider: str
    label: str
    input_usd: float  # per million tokens
    output_usd: float


MODELS = {m.id: m for m in (
    Model("gemini-3.8-flash", "gemini", "Gemini 3.8 Flash: balanced", 1.50, 7.50),
    Model("gemini-3.5-flash-lite", "gemini", "Gemini 3.5 Flash-Lite: lowest cost", 0.30, 2.50),
    Model("gemini-4-carbon", "gemini", "Gemini 4 Carbon: most thorough", 4.00, 20.00),
    Model("claude-haiku-5-5", "claude", "Claude Haiku 5.5: lowest cost", 0.10, 0.50),
    Model("claude-sonnet-5-6", "claude", "Claude Sonnet 5.6: balanced", 2.00, 10.00),
    Model("claude-opus-5-6", "claude", "Claude Opus 5.6: most thorough", 4.00, 20.00),
)}
DEFAULT_MODEL = "gemini-3.8-flash"
REPLACED = {"gemini-4-argon": "gemini-4-carbon"}  # shut down by Google on 15 December 2026


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """An estimate at list price. Long-prompt surcharges and discounts are not included."""
    m = MODELS.get(model)
    return round((input_tokens * m.input_usd + output_tokens * m.output_usd) / 1e6, 6) if m else 0.0
