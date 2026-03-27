import base64
import hashlib
import json
from typing import Dict, Optional

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


class CredentialCipher:
    def __init__(self) -> None:
        current_seed = settings.credential_encryption_key or settings.jwt_secret_key
        self._current_key_id = settings.credential_encryption_key_id
        self._fernets = {
            self._current_key_id: self._build_fernet(current_seed),
        }
        for key_id, seed in settings.credential_encryption_previous_keys.items():
            if key_id == self._current_key_id:
                continue
            self._fernets[key_id] = self._build_fernet(seed)

    @staticmethod
    def _build_fernet(seed: str) -> Fernet:
        digest = hashlib.sha256(seed.encode("utf-8")).digest()
        return Fernet(base64.urlsafe_b64encode(digest))

    @property
    def current_algorithm(self) -> str:
        return f"FERNET:{self._current_key_id}"

    def encrypt(self, payload: Dict[str, str]) -> str:
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        token = self._fernets[self._current_key_id].encrypt(serialized).decode("utf-8")
        return f"{self._current_key_id}:{token}"

    def decrypt(self, payload: str) -> Dict[str, str]:
        _, decrypted = self._decrypt_with_key(payload)
        return json.loads(decrypted)

    def needs_rotation(self, payload: str) -> bool:
        key_id, _ = self._split_payload(payload)
        if key_id is None:
            return True
        return key_id != self._current_key_id

    def rotate_ciphertext(self, payload: str) -> str:
        if not self.needs_rotation(payload):
            return payload
        return self.encrypt(self.decrypt(payload))

    def _decrypt_with_key(self, payload: str) -> tuple[Optional[str], str]:
        key_id, token = self._split_payload(payload)

        if key_id is not None and key_id in self._fernets:
            decrypted = self._fernets[key_id].decrypt(token.encode("utf-8")).decode("utf-8")
            return key_id, decrypted

        if key_id is not None and key_id not in self._fernets:
            raise InvalidToken(f"Unknown credential encryption key id: {key_id}")

        for legacy_key_id, fernet in self._fernets.items():
            try:
                decrypted = fernet.decrypt(payload.encode("utf-8")).decode("utf-8")
                return legacy_key_id, decrypted
            except InvalidToken:
                continue

        raise InvalidToken("Unable to decrypt credential payload with configured keys")

    @staticmethod
    def _split_payload(payload: str) -> tuple[Optional[str], str]:
        if ":" not in payload:
            return None, payload
        key_id, token = payload.split(":", 1)
        if not key_id.strip() or not token.strip():
            return None, payload
        return key_id.strip(), token.strip()


credential_cipher = CredentialCipher()
