from __future__ import annotations

import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from app.core.config import get_settings


def _get_fernet() -> Fernet:
    """Derives a deterministic authenticated Fernet key from the server secret (never exposed to clients)."""
    secret = get_settings().effective_secret_key.encode("utf-8")
    digest = hashlib.sha256(b"festrescue-ai-cred-key-v2:" + secret).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        raise ValueError("Cannot encrypt an empty secret.")
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Stored credential could not be decrypted with current server key.") from exc


def mask_api_key(api_key: str) -> str:
    """Returns a safe masked preview like nvapi-************1234 without leaking secrets."""
    k = (api_key or "").strip()
    if not k:
        return ""
    if k.startswith("nvapi-") and len(k) > 10:
        return f"nvapi-************{k[-4:]}"
    if len(k) <= 6:
        return "*" * len(k)
    return f"{k[:3]}************{k[-4:]}"

