import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
from app.core.config import settings
from jose import JWTError, jwt

SECRET_KEY = hashlib.sha256(settings.secret_key.encode()).hexdigest()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 30
API_KEY_PREFIX = "pc_"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_access_token(user_id: str, scopes: list[str] | None = None) -> str:
    expires = datetime.now(UTC) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": user_id,
        "exp": expires,
        "type": "access",
    }
    if scopes:
        payload["scopes"] = " ".join(scopes)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(user_id: str) -> str:
    token = str(uuid.uuid4()) + secrets.token_hex(32)
    expires = datetime.now(UTC) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    payload: dict[str, Any] = {
        "sub": user_id,
        "jti": hash_token(token),
        "exp": expires,
        "type": "refresh",
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "access":
            return None
        return payload
    except JWTError:
        return None


def decode_refresh_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "refresh":
            return None
        return payload
    except JWTError:
        return None


def generate_api_key() -> tuple[str, str, str]:
    """The raw key, its hash, and the prefix stored for display.

    Annotated `tuple[str, str]` while returning three values. Every caller
    unpacked three correctly, so nothing broke — but the annotation was the
    only description of what this returns, and it was wrong.
    """
    key = API_KEY_PREFIX + secrets.token_hex(32)
    key_hash_hashed = hash_token(key)
    prefix = key[:8]
    return key, key_hash_hashed, prefix


def parse_scopes(scopes_str: str | None) -> list[str]:
    if not scopes_str:
        return []
    return [s.strip() for s in scopes_str.split(",") if s.strip()]


def serialize_scopes(scopes: list[str]) -> str:
    return ",".join(scopes)
