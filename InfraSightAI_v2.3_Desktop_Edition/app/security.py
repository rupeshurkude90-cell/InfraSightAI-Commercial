"""InfraSight AI commercial security primitives."""
import hashlib
import hmac
import secrets
import time
from typing import Optional

TOKEN_BYTES = 32


def generate_secret() -> str:
    """Generate a cryptographically secure 256-bit secret."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_secret(secret: str) -> str:
    """SHA-256 hash for high-entropy, randomly generated tokens."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def verify_secret(secret: str, stored_hash: str) -> bool:
    """Constant-time comparison of a supplied secret against its hash."""
    if not secret or not stored_hash:
        return False
    return hmac.compare_digest(hash_secret(secret), stored_hash)


def generate_agent_id() -> str:
    """Generate a non-guessable Agent identifier."""
    return "agt_" + secrets.token_hex(16)


def generate_enrollment_token() -> str:
    """Generate a one-time enrollment token."""
    return "enr_" + generate_secret()


def token_expiry(minutes: int = 15) -> int:
    """Return enrollment-token expiry as a Unix timestamp."""
    return int(time.time()) + (minutes * 60)


def is_expired(expires_at: Optional[int]) -> bool:
    return expires_at is None or int(time.time()) >= int(expires_at)
