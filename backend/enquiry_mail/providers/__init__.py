"""AI providers. Only this package talks to them."""
from .base import DEFAULT_MODEL, MODELS, REPLACED, Attachment, Model, Provider, ProviderError, Request, Result, cost_usd


def create(model: str, api_key: str) -> Provider:
    model = REPLACED.get(model, model)
    known = MODELS.get(model)
    if not known:
        raise ProviderError("model", f"{model} is not a supported model. Choose another in Settings.")
    if known.provider == "claude":
        from .claude import Claude
        return Claude(api_key, model)
    from .gemini import Gemini
    return Gemini(api_key, model)


__all__ = ["DEFAULT_MODEL", "MODELS", "REPLACED", "Attachment", "Model", "Provider", "ProviderError", "Request", "Result", "cost_usd", "create"]
