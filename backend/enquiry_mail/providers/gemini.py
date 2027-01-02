"""Google Gemini through the stateless generateContent method.

Google's newer Interactions API stores requests by default, so it is not used for customer email.
"""
from __future__ import annotations

import random
import re
import time

import httpx

from .base import ProviderError, Request, Result

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY = {408, 429, 500, 502, 503, 504}
MAX_OUTPUT = 32_768
MAX_WAIT = 20.0


class Gemini:
    name = "Gemini"

    def __init__(self, api_key: str, model: str, *, client: httpx.Client | None = None, attempts: int = 3, sleep=time.sleep):
        if not api_key:
            raise ProviderError("no_key", "No Gemini API key is set up.")
        self.model, self._key, self._attempts, self._sleep = model, api_key, attempts, sleep
        self._client = client or httpx.Client(timeout=httpx.Timeout(120, connect=10))

    def _body(self, r: Request) -> dict:
        parts: list[dict] = []
        for a in r.attachments:
            parts += [{"text": f"File {a.name}:"}, {"inlineData": {"mimeType": a.mime_type, "data": a.data_b64}}]
        return {
            "systemInstruction": {"parts": [{"text": r.system}]},
            "contents": [{"role": "user", "parts": [*parts, {"text": r.prompt}]}],
            "generationConfig": {
                "maxOutputTokens": MAX_OUTPUT,
                "responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": r.schema}},
            },
        }

    def complete(self, request: Request) -> Result:
        url, body = URL.format(model=self.model), self._body(request)
        error = ProviderError("unavailable", "Gemini could not be reached.")
        for attempt in range(self._attempts):
            wait = min(MAX_WAIT, 1.5 * 2 ** attempt) * (0.7 + random.random() * 0.6)
            try:
                res = self._client.post(url, json=body, headers={"x-goog-api-key": self._key})
            except httpx.TimeoutException:
                error = ProviderError("timeout", "Gemini took too long to answer. Try again.", retryable=True)
            except httpx.HTTPError:
                error = ProviderError("network", "Gemini could not be reached. Check the internet connection.", retryable=True)
            else:
                if res.status_code == 200:
                    return self._read(res)
                error = self._explain(res)
                if res.status_code not in RETRY:
                    raise error
                asked = _retry_after(res)
                if asked is not None:
                    if asked > MAX_WAIT:
                        raise error  # waiting this long would only look like a hang
                    wait = max(wait, asked)
            if attempt + 1 < self._attempts:
                self._sleep(wait)
        raise error

    def _read(self, res: httpx.Response) -> Result:
        try:
            data = res.json()
        except ValueError:
            raise ProviderError("invalid_output", "Gemini's answer could not be read.", retryable=True) from None
        if not isinstance(data, dict):
            raise ProviderError("invalid_output", "Gemini's answer could not be read.", retryable=True)
        if (data.get("promptFeedback") or {}).get("blockReason"):
            raise ProviderError("blocked", "Gemini declined to read this email. Check it by hand.")
        candidate = (data.get("candidates") or [{}])[0]
        reason = candidate.get("finishReason")
        if reason == "MAX_TOKENS":
            raise ProviderError("too_long", "The answer was too long to finish. Try fewer files or a shorter checklist.")
        if reason != "STOP":
            raise ProviderError("blocked", "Gemini could not complete this check. Check this email by hand.")
        text = "".join(p.get("text", "") for p in (candidate.get("content") or {}).get("parts", []) if not p.get("thought"))
        if not text.strip():
            raise ProviderError("invalid_output", "Gemini returned an empty answer.", retryable=True)
        used = data.get("usageMetadata") or {}
        return Result(text, int(used.get("promptTokenCount") or 0), int(used.get("candidatesTokenCount") or 0) + int(used.get("thoughtsTokenCount") or 0))

    def _explain(self, res: httpx.Response) -> ProviderError:
        code = res.status_code
        try:
            detail = str((res.json().get("error") or {}).get("message", ""))
        except (ValueError, AttributeError):
            detail = ""
        if code == 401 or (code == 400 and re.search(r"api key", detail, re.I)):
            return ProviderError("auth", "Gemini did not accept the API key. Check it in Settings.")
        if code == 403:
            return ProviderError("auth", "This Gemini API key is not allowed to do that. Check its restrictions in Google AI Studio.")
        if code == 404:
            return ProviderError("model", f"The model {self.model} is not available to this key. Choose another in Settings.")
        if code == 413:
            return ProviderError("too_large", "The files are too large for Gemini.")
        if code == 429:
            return ProviderError("rate_limit", "Gemini's usage limit was reached. Wait a minute, or check the plan for this key.", retryable=True)
        if code >= 500:
            return ProviderError("unavailable", "Gemini is busy. Try again in a moment.", retryable=True)
        # The provider's own text can repeat parts of the request, so only the code is passed on.
        return ProviderError("rejected", f"Gemini did not accept the request (code {code}).")


def _retry_after(res: httpx.Response) -> float | None:
    header = res.headers.get("retry-after", "")
    if re.fullmatch(r"\d+(\.\d+)?", header):
        return float(header)
    try:
        for d in (res.json().get("error") or {}).get("details", []):
            if m := re.fullmatch(r"(\d+(?:\.\d+)?)s", str(d.get("retryDelay", ""))):
                return float(m[1])
    except (ValueError, AttributeError, TypeError):
        pass
    return None
