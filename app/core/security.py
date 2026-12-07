"""Password hashing (scrypt), JWT access tokens, secret encryption and webhook signatures."""

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.errors import AuthError

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=_N, r=_R, p=_P)
        return hmac.compare_digest(actual, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


def create_token(secret: str, user_id: str, now: datetime, ttl_seconds: int) -> str:
    claims = {"sub": user_id, "iat": now, "exp": now + timedelta(seconds=ttl_seconds), "iss": "flowpilot"}
    return jwt.encode(claims, secret, algorithm="HS256")


def decode_token(secret: str, token: str) -> str:
    try:
        claims = jwt.decode(
            token, secret, algorithms=["HS256"], issuer="flowpilot", options={"require": ["sub", "exp", "iss"]}
        )
    except jwt.PyJWTError as exc:
        raise AuthError("Invalid or expired token") from exc
    return claims["sub"]


class SecretBox:
    def __init__(self, key: str):
        try:
            self._fernet = Fernet(key.encode())
        except (ValueError, TypeError) as exc:
            raise RuntimeError("ENCRYPTION_KEY must be a urlsafe base64 32-byte Fernet key") from exc

    def encrypt(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, value: str) -> str:
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken as exc:
            raise RuntimeError("Stored secret cannot be decrypted with the current ENCRYPTION_KEY") from exc


def sign_webhook(secret: str, timestamp: str, idempotency_key: str, body: bytes) -> str:
    message = timestamp.encode() + b"." + idempotency_key.encode() + b"." + body
    return "sha256=" + hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
