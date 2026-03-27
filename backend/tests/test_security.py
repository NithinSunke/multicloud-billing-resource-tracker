from jose import jwt

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash, verify_password


def test_password_hash_round_trip() -> None:
    password = "Password#123"

    password_hash = get_password_hash(password)

    assert password_hash != password
    assert password_hash.startswith("$2")
    assert verify_password(password, password_hash) is True
    assert verify_password("WrongPassword#123", password_hash) is False


def test_access_token_contains_subject_claim() -> None:
    token = create_access_token("phase3.user@multicloud.local")

    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )

    assert payload["sub"] == "phase3.user@multicloud.local"
    assert "exp" in payload


def test_verify_password_returns_false_for_invalid_hash() -> None:
    assert verify_password("Password#123", "not-a-valid-hash") is False
