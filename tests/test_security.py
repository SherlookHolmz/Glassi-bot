import pytest

from app.core.security import FernetCipher


def test_fernet_round_trip_and_ciphertext_is_not_plaintext():
    cipher = FernetCipher(FernetCipher.generate_key())
    plaintext = "provider-api-key-should-never-be-logged"
    encrypted = cipher.encrypt(plaintext)
    assert plaintext not in encrypted
    assert cipher.decrypt(encrypted) == plaintext


def test_fernet_rejects_tampered_ciphertext():
    cipher = FernetCipher(FernetCipher.generate_key())
    with pytest.raises(ValueError, match="invalid or has been modified"):
        cipher.decrypt("not-a-valid-token")


def test_fernet_rejects_invalid_key():
    with pytest.raises(ValueError, match="valid URL-safe base64 Fernet key"):
        FernetCipher("invalid")
