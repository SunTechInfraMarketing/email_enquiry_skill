"""Keys and tokens, kept in the operating system's own store (Windows Credential Manager, macOS Keychain)."""
from __future__ import annotations

import keyring
from keyring.errors import KeyringError

from .errors import AppError

SERVICE = "EnquiryMail"
API_KEYS = ("gemini_api_key", "claude_api_key")
NAMES = (*API_KEYS, "google_client_secret", "google_refresh_token", "pairing_token_hash")


def _check(name: str) -> None:
    if name not in NAMES:
        raise ValueError("unknown secret")
    where = type(keyring.get_keyring()).__module__
    if "fail" in where.split(".") or "null" in where.split(".") or where.startswith("keyrings.alt"):
        raise AppError("no_secret_store", "This computer has no secure place for keys, so none can be saved.", 500)


def get(name: str) -> str:
    _check(name)
    try:
        return keyring.get_password(SERVICE, name) or ""
    except KeyringError:
        raise AppError("no_secret_store", "Saved keys could not be opened. Unlock this computer's credential store and try again.", 500) from None


def put(name: str, value: str) -> None:
    _check(name)
    try:
        keyring.set_password(SERVICE, name, value)
    except KeyringError:
        raise AppError("no_secret_store", "The key could not be saved in this computer's credential store.", 500) from None


def delete(name: str) -> None:
    _check(name)
    try:
        if keyring.get_password(SERVICE, name) is not None:
            keyring.delete_password(SERVICE, name)
    except KeyringError:
        raise AppError("no_secret_store", "The saved key could not be removed. Remove EnquiryMail entries in this computer's credential store.", 500) from None
