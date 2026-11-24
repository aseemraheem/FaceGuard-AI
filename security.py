"""Password hashing and encryption of biometric data.

* Passwords: PBKDF2-HMAC-SHA256 with a random salt (never stored in plain text).
* Face embeddings: encrypted with Fernet (AES-128-CBC + HMAC) before they are
  written to SQLite. The key lives in secrets/biometric.key - keep it private
  and back it up together with your database backups, otherwise the stored
  faces cannot be decrypted.
"""
import hashlib
import hmac
import json
import logging
import os
import secrets
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)

PBKDF2_ITERATIONS = 240_000


class VaultError(Exception):
    """Raised when biometric data cannot be encrypted or decrypted."""


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    """Return (salt_hex, hash_hex)."""
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return salt.hex(), digest.hex()


def verify_password(password: str, salt_hex: str, hash_hex: str) -> bool:
    _, candidate = hash_password(password, bytes.fromhex(salt_hex))
    return hmac.compare_digest(candidate, hash_hex)  # constant-time compare


class BiometricVault:
    """Encrypts/decrypts lists of face embeddings."""

    def __init__(self, key_path: Path):
        self.key_path = Path(key_path)
        self._fernet = Fernet(self._load_or_create_key())

    def _load_or_create_key(self) -> bytes:
        try:
            if self.key_path.exists():
                return self.key_path.read_bytes().strip()
            self.key_path.parent.mkdir(parents=True, exist_ok=True)
            key = Fernet.generate_key()
            self.key_path.write_bytes(key)
            try:
                os.chmod(self.key_path, 0o600)   # best effort (limited effect on Windows)
            except OSError:
                pass
            logger.info("Created new biometric encryption key.")
            return key
        except OSError as exc:
            raise VaultError(f"Cannot access the encryption key file: {exc}") from exc

    def encrypt_embeddings(self, embeddings: list[list[float]]) -> bytes:
        payload = json.dumps(embeddings).encode("utf-8")
        return self._fernet.encrypt(payload)

    def decrypt_embeddings(self, blob: bytes) -> list[list[float]]:
        try:
            return json.loads(self._fernet.decrypt(bytes(blob)).decode("utf-8"))
        except (InvalidToken, ValueError) as exc:
            raise VaultError("Stored face data could not be decrypted (wrong key?).") from exc
