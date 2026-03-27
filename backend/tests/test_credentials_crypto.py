from app.core.credentials_crypto import credential_cipher


def test_credentials_round_trip_encryption() -> None:
    credentials = {
        "access_key": "AKIAEXAMPLE123",
        "secret_key": "secret-example-value",
    }

    encrypted = credential_cipher.encrypt(credentials)
    decrypted = credential_cipher.decrypt(encrypted)

    assert encrypted != str(credentials)
    assert "AKIAEXAMPLE123" not in encrypted
    assert decrypted == credentials
