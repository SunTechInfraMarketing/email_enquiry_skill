"""Anthropic Claude through its official SDK. Optional: install with  pip install "enquiry-mail[claude]"."""
from __future__ import annotations

from .base import ProviderError, Request, Result

MAX_OUTPUT = 16_000


class Claude:
    name = "Claude"

    def __init__(self, api_key: str, model: str, *, base_url: str | None = None, max_retries: int = 2):
        if not api_key:
            raise ProviderError("no_key", "No Claude API key is set up.")
        try:
            import anthropic
        except ImportError:
            raise ProviderError("not_installed", "Claude support is not installed. Run setup again and choose Claude.") from None
        self._sdk, self.model = anthropic, model
        self._client = anthropic.Anthropic(api_key=api_key, timeout=120.0, max_retries=max_retries, **({"base_url": base_url} if base_url else {}))

    def complete(self, request: Request) -> Result:
        sdk = self._sdk
        content: list[dict] = []
        for a in request.attachments:
            kind = "image" if a.mime_type.startswith("image/") else "document"
            content += [{"type": "text", "text": f"File {a.name}:"}, {"type": kind, "source": {"type": "base64", "media_type": a.mime_type, "data": a.data_b64}}]
        content.append({"type": "text", "text": request.prompt})
        try:
            r = self._client.messages.create(
                model=self.model, max_tokens=MAX_OUTPUT, system=request.system, messages=[{"role": "user", "content": content}],
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": request.schema}})
        except sdk.AuthenticationError:
            raise ProviderError("auth", "Claude did not accept the API key. Check it in Settings.") from None
        except sdk.PermissionDeniedError:
            raise ProviderError("auth", "This Claude API key is not allowed to do that.") from None
        except sdk.NotFoundError:
            raise ProviderError("model", f"The model {self.model} is not available to this key. Choose another in Settings.") from None
        except sdk.RateLimitError:
            raise ProviderError("rate_limit", "Claude's usage limit was reached. Wait a minute and try again.", retryable=True) from None
        except sdk.APITimeoutError:
            raise ProviderError("timeout", "Claude took too long to answer. Try again.", retryable=True) from None
        except sdk.APIStatusError as e:
            if e.status_code >= 500:
                raise ProviderError("unavailable", "Claude is busy. Try again in a moment.", retryable=True) from None
            raise ProviderError("rejected", f"Claude did not accept the request (code {e.status_code}).") from None
        except sdk.APIConnectionError:
            raise ProviderError("network", "Claude could not be reached. Check the internet connection.", retryable=True) from None
        if r.stop_reason == "max_tokens":
            raise ProviderError("too_long", "The answer was too long to finish. Try fewer files or a shorter checklist.")
        if r.stop_reason == "refusal":
            raise ProviderError("blocked", "Claude declined to read this email. Check it by hand.")
        if r.stop_reason != "end_turn":  # includes schema_enforcement_failed
            raise ProviderError("invalid_output", "Claude's answer could not be used. Try again.", retryable=True)
        text = next((b.text for b in reversed(r.content) if b.type == "text"), "")
        if not text.strip():
            raise ProviderError("invalid_output", "Claude returned an empty answer.", retryable=True)
        return Result(text, r.usage.input_tokens, r.usage.output_tokens)
