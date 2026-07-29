"""Tests for auth utilities and schemas (no DB required)."""

from app.core.auth import (
    hash_password,
    verify_password,
    hash_token,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    generate_api_key,
    parse_scopes,
    serialize_scopes,
)


def test_password_hashing():
    password = "my-secure-password-123"
    hashed = hash_password(password)
    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong-password", hashed)


def test_password_hashing_is_deterministic():
    password = "test-password"
    hashed1 = hash_password(password)
    hashed2 = hash_password(password)
    assert hashed1 != hashed2  # bcrypt uses different salts
    assert verify_password(password, hashed1)
    assert verify_password(password, hashed2)


def test_hash_token():
    token = "my-token-value"
    hashed = hash_token(token)
    assert isinstance(hashed, str)
    assert len(hashed) == 64  # SHA-256 hex digest
    assert hash_token(token) == hash_token(token)  # deterministic


def test_create_and_decode_access_token():
    user_id = "123e4567-e89b-12d3-a456-426614174000"
    token = create_access_token(user_id)
    assert token is not None
    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == user_id
    assert decoded["type"] == "access"
    assert "exp" in decoded


def test_access_token_with_scopes():
    user_id = "test-user-id"
    scopes = ["properties:read", "ml:predict"]
    token = create_access_token(user_id, scopes)
    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["scopes"] == "properties:read ml:predict"


def test_access_token_without_scopes():
    token = create_access_token("user-1")
    decoded = decode_access_token(token)
    assert decoded is not None
    assert "scopes" not in decoded


def test_create_and_decode_refresh_token():
    user_id = "test-user-id"
    token = create_refresh_token(user_id)
    assert token is not None
    decoded = decode_refresh_token(token)
    assert decoded is not None
    assert decoded["sub"] == user_id
    assert decoded["type"] == "refresh"
    assert "jti" in decoded


def test_decode_invalid_token():
    assert decode_access_token("invalid-token") is None
    assert decode_refresh_token("invalid-token") is None


def test_decode_wrong_token_type():
    refresh_token = create_refresh_token("user-id")
    assert decode_access_token(refresh_token) is None  # refresh token can't be access

    access_token = create_access_token("user-id")
    assert decode_refresh_token(access_token) is None  # access token can't be refresh


def test_generate_api_key():
    key, key_hash, prefix = generate_api_key()
    assert key.startswith("pc_")
    assert len(key) > 20
    assert isinstance(key_hash, str)
    assert len(key_hash) == 64
    assert prefix.startswith("pc_")
    assert hash_token(key) == key_hash  # key should hash to key_hash


def test_generate_api_key_unique():
    keys = set()
    for _ in range(100):
        key, _, _ = generate_api_key()
        keys.add(key)
    assert len(keys) == 100  # all keys should be unique


def test_parse_scopes():
    assert parse_scopes(None) == []
    assert parse_scopes("") == []
    assert parse_scopes("properties:read") == ["properties:read"]
    assert parse_scopes("properties:read,ml:predict") == ["properties:read", "ml:predict"]
    assert parse_scopes("  a , b , c  ") == ["a", "b", "c"]


def test_serialize_scopes():
    assert serialize_scopes([]) == ""
    assert serialize_scopes(["properties:read"]) == "properties:read"
    assert serialize_scopes(["properties:read", "ml:predict"]) == "properties:read,ml:predict"


def test_parse_serialize_roundtrip():
    scopes = ["properties:read", "ml:predict", "admin"]
    assert parse_scopes(serialize_scopes(scopes)) == scopes


def test_access_token_expiry():
    from datetime import datetime, timezone, timedelta
    user_id = "test-user"
    token = create_access_token(user_id)
    decoded = decode_access_token(token)
    assert decoded is not None
    exp = datetime.fromtimestamp(decoded["exp"], tz=timezone.utc)
    now = datetime.now(timezone.utc)
    assert exp > now
    assert exp < now + timedelta(hours=1)  # should be ~30 minutes


def test_message_validation():
    """Test that auth schemas validate properly."""
    from pydantic import ValidationError
    from app.core.auth_schemas import (
        RegisterRequest,
        LoginRequest,
        ChangePasswordRequest,
        ApiKeyCreateRequest,
    )

    req = RegisterRequest(email="test@example.com", display_name="Test User", password="password123")
    assert req.email == "test@example.com"

    try:
        RegisterRequest(email="test@example.com", display_name="Test", password="short")
        assert False, "Should have raised ValidationError"
    except ValidationError:
        pass

    try:
        RegisterRequest(email="", display_name="Test", password="password123")
        assert False, "Should have raised ValidationError"
    except ValidationError:
        pass

    login = LoginRequest(email="test@example.com", password="password123")
    assert login.email == "test@example.com"

    ak = ApiKeyCreateRequest(name="My Key", scopes=["properties:read"])
    assert ak.name == "My Key"
    assert ak.scopes == ["properties:read"]

    cp = ChangePasswordRequest(current_password="old", new_password="new-password-123")
    assert len(cp.new_password) >= 8
