"""Settings, kept in one small file on this computer. Keys are not settings: see secrets.py."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .engine.assessment import PUBLIC_DOMAINS
from .providers import DEFAULT_MODEL, MODELS, REPLACED

PACKAGED = Path(__file__).resolve().parents[2] / "data"
PORT = 8765


def data_dir() -> Path:
    if home := os.environ.get("ENQUIRY_MAIL_HOME"):
        path = Path(home)
    elif sys.platform == "win32":
        path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "EnquiryMail"
    else:
        path = Path.home() / ".enquiry-mail"
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


class Settings(BaseModel, extra="ignore"):
    use_ai: bool = False  # off until a person agrees that email text goes to the chosen AI
    model: str = DEFAULT_MODEL
    reply_mode: Literal["auto", "template", "ai"] = "auto"
    auto_analyse: bool = True  # opening a conversation starts its check. Whether the AI sees it is use_ai's business
    reply_language: Literal["", "en", "hi"] = ""  # empty: the customer's language
    our_domains: list[str] = Field(default_factory=list, max_length=20)
    daily_ai_calls: int = Field(default=150, ge=1, le=5000)
    keep_days: int = Field(default=90, ge=1, le=365)  # how long the activity list, AI usage and draft records are kept
    mcp_drafts: bool = False  # whether AI clients may ask to create a draft
    google_client_id: str = ""
    account: str = ""
    extension_origin: str = ""

    @field_validator("model")
    @classmethod
    def _model(cls, v: str) -> str:
        v = REPLACED.get(v, v)
        if v not in MODELS:
            raise ValueError("This model is not supported.")
        return v

    @field_validator("our_domains")
    @classmethod
    def _domains(cls, v: list[str]) -> list[str]:
        out = []
        for d in v:
            d = d.strip().lower().lstrip("@")
            if not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", d):
                raise ValueError(f"'{d[:60]}' is not a domain. Use a form such as company.com.")
            if d in PUBLIC_DOMAINS:
                raise ValueError(f"{d} is used by many people, so it cannot be your company's domain.")
            out.append(d)
        return list(dict.fromkeys(out))


# What the Settings page may change. The rest is set by the service itself.
EDITABLE = {"use_ai", "model", "reply_mode", "auto_analyse", "reply_language", "our_domains", "daily_ai_calls", "keep_days", "mcp_drafts"}


def write_json(path: Path, data) -> None:
    """Written to a second file first, so a crash cannot leave half a file."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, path)


def load(folder: Path) -> Settings:
    path = folder / "settings.json"
    if not path.exists():
        return Settings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return Settings.model_validate(raw)
    except ValueError:
        # One bad value, such as a model that was removed, must not lose the others.
        good = {}
        for k, v in (raw if "raw" in locals() and isinstance(raw, dict) else {}).items():
            try:
                Settings.model_validate({k: v})
                good[k] = v
            except ValueError:
                continue
        return Settings.model_validate(good)
