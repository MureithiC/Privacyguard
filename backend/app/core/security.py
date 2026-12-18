"""Password hashing (Argon2id), opaque session tokens, verification codes, TOTP."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from functools import lru_cache

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

# RFC 9106 "second recommended" (low-memory) profile: t=3, m=64 MiB, p=4. Argon2id is the default type.
_hasher = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=4)

# A short deny-list of the most common passwords; production should add the HIBP range check (client-side).
COMMON_PASSWORDS = {
    "password", "password1", "password123", "123456789012", "qwertyuiop", "iloveyou", "letmein123",
    "welcome123", "admin123456", "passw0rd", "123456789", "1234567890", "qwerty123456", "football123",
}  # fmt: skip


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


@lru_cache
def _dummy_hash() -> str:
    return hash_password(secrets.token_urlsafe(16))


def burn_password_check() -> None:
    """Spend the same time as a real check, so unknown emails aren't revealed by timing."""
    verify_password(_dummy_hash(), "not-the-password")


def password_problems(password: str, email: str | None = None) -> list[str]:
    problems = []
    if len(password) < 12:
        problems.append("Password must be at least 12 characters.")
    if len(password) > 256:
        problems.append("Password must be at most 256 characters.")
    if password.lower() in COMMON_PASSWORDS:
        problems.append("This password is too common.")
    if email and email.split("@")[0].lower() in password.lower() and len(email.split("@")[0]) >= 4:
        problems.append("Password must not contain your email name.")
    return problems


def new_token() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_code(code: str, salt: str) -> str:
    return hmac.new(get_settings().secret_key.encode(), f"{salt}:{code}".encode(), hashlib.sha256).hexdigest()


def ip_hmac(ip: str | None) -> str | None:
    if not ip:
        return None
    return hmac.new(get_settings().secret_key.encode(), f"ip:{ip}".encode(), hashlib.sha256).hexdigest()


def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(secret: str, account: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=account, issuer_name="PrivacyGuard")


def verify_totp(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code.strip(), valid_window=1)
