"""Authenticated per-attribute encryption and RSA key wrapping."""

import base64
import json
from itertools import count

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


NONCE_SIZE = 12
TAG_SIZE = 16


def _oaep() -> padding.OAEP:
    return padding.OAEP(
        mgf=padding.MGF1(hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=None,
    )


def _aad(record_id: str, column: str) -> bytes:
    return json.dumps([record_id, column], separators=(",", ":")).encode("utf-8")


def encode_attribute(value: str | int) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def generate_recipient_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


class AttributeEncryptor:
    """Own a fresh AES-128 key and allocate each nonce once under that key."""

    def __init__(self) -> None:
        self._key = AESGCM.generate_key(bit_length=128)
        self._cipher = AESGCM(self._key)
        self._nonces = count()

    def wrap_key(self, recipient: rsa.RSAPublicKey) -> bytes:
        return recipient.encrypt(self._key, _oaep())

    def encrypt(self, record_id: str, column: str, value: str | int) -> str:
        nonce = next(self._nonces).to_bytes(NONCE_SIZE, "big")
        plaintext = encode_attribute(value)
        ciphertext_and_tag = self._cipher.encrypt(nonce, plaintext, _aad(record_id, column))
        return base64.b64encode(nonce + ciphertext_and_tag).decode("ascii")


def unwrap_key(wrapped_key: bytes, recipient: rsa.RSAPrivateKey) -> bytes:
    return recipient.decrypt(wrapped_key, _oaep())


def decrypt_attribute(
    key: bytes, record_id: str, column: str, encrypted_value: str
) -> str | int:
    """Authenticate the cell and recover its original JSON scalar."""
    payload = base64.b64decode(encrypted_value, validate=True)
    if len(payload) < NONCE_SIZE + TAG_SIZE:
        raise ValueError("El atributo cifrado está incompleto.")
    plaintext = AESGCM(key).decrypt(
        payload[:NONCE_SIZE], payload[NONCE_SIZE:], _aad(record_id, column)
    )
    return json.loads(plaintext)
