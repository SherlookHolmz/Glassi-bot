from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken


class FernetCipher:
    """Small authenticated-encryption wrapper for application-managed secrets."""

    def __init__(self, key: str | bytes) -> None:
        raw_key = key.encode("ascii") if isinstance(key, str) else key
        try:
            self._fernet = Fernet(raw_key)
        except (TypeError, ValueError) as exc:
            raise ValueError("FERNET_KEY must be a valid URL-safe base64 Fernet key") from exc

    @staticmethod
    def generate_key() -> str:
        return Fernet.generate_key().decode("ascii")

    def encrypt(self, plaintext: str) -> str:
        if not isinstance(plaintext, str):
            raise TypeError("plaintext must be a string")
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        if not isinstance(token, str):
            raise TypeError("token must be a string")
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError) as exc:
            raise ValueError("Encrypted value is invalid or has been modified") from exc
