"""Field-level encryption (AES-256-GCM) and keyed fingerprints (HMAC-SHA256).

Ciphertext format:  v1:<key_id>:<base64(nonce(12) || ciphertext || tag(16))>
Associated data binds a ciphertext to its context (e.g. "personal_identifiers.value:<owner_id>"),
so a value copied into another row or column fails to decrypt.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import unicodedata
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

_VERSION = "v1"


class CryptoError(Exception):
    pass


def _parse_keys(spec: str) -> list[tuple[str, bytes]]:
    keys: list[tuple[str, bytes]] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        key_id, _, b64 = part.partition(":")
        raw = base64.b64decode(b64)
        if len(raw) != 32:
            raise CryptoError(f"Encryption key {key_id!r} must be 32 bytes (AES-256)")
        keys.append((key_id, raw))
    if not keys:
        raise CryptoError("No data encryption keys configured")
    return keys


class FieldCipher:
    def __init__(self, key_spec: str, fingerprint_key_b64: str):
        keys = _parse_keys(key_spec)
        self._primary_id = keys[0][0]
        self._keys = {kid: AESGCM(raw) for kid, raw in keys}
        self._fp_key = base64.b64decode(fingerprint_key_b64)
        if len(self._fp_key) < 32:
            raise CryptoError("Fingerprint key must be at least 32 bytes")

    def encrypt(self, plaintext: str, context: str) -> str:
        nonce = os.urandom(12)
        ct = self._keys[self._primary_id].encrypt(nonce, plaintext.encode("utf-8"), context.encode())
        return f"{_VERSION}:{self._primary_id}:{base64.b64encode(nonce + ct).decode()}"

    def decrypt(self, token: str, context: str) -> str:
        try:
            version, key_id, b64 = token.split(":", 2)
            if version != _VERSION:
                raise CryptoError("Unsupported ciphertext version")
            blob = base64.b64decode(b64)
            aes = self._keys[key_id]
            return aes.decrypt(blob[:12], blob[12:], context.encode()).decode("utf-8")
        except CryptoError:
            raise
        except Exception as exc:  # InvalidTag, KeyError, ValueError
            raise CryptoError("Unable to decrypt value") from exc

    def needs_rotation(self, token: str) -> bool:
        return token.split(":", 2)[1] != self._primary_id

    def fingerprint(self, kind: str, value: str) -> str:
        msg = f"{kind}\x1f{normalise(value)}".encode()
        return hmac.new(self._fp_key, msg, hashlib.sha256).hexdigest()


def normalise(value: str) -> str:
    """Case-fold, NFKC-normalise and collapse whitespace so lookups are stable."""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


@lru_cache
def get_cipher() -> FieldCipher:
    s = get_settings()
    return FieldCipher(s.data_encryption_keys, s.fingerprint_key)


def sha256_hex(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()
