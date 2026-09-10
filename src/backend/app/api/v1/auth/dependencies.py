import uuid
from datetime import UTC, datetime

from app.core.auth import decode_access_token, hash_token, parse_scopes
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.auth import ApiKey, User
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_
from sqlalchemy.orm import Session

bearer_scheme = HTTPBearer(auto_error=False)

# Set on the User instance returned by `get_current_user` when the caller
# authenticated with an API key rather than an access token. It is a transient
# attribute, never a mapped column: it describes THIS request's credential, not
# the user.
#
# It exists because a key's scopes were previously recorded and then ignored —
# `_check_api_key` returned the owning User and `require_scope` read
# `user.scopes`, so a key created with scopes=["properties:read"] carried its
# owner's full privileges, superuser included. Scoping a key was presented as a
# security control and was not one.
API_KEY_SCOPES = "_request_api_key_scopes"


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    if credentials is None:
        return None
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        return _check_api_key(credentials.credentials, db)
    user_id = payload.get("sub")
    if user_id is None:
        return None
    # ValueError only, for a `sub` that is not a UUID. Catching bare Exception
    # here turned every database fault — a dropped connection, a pool timeout —
    # into an anonymous request and then a 401, so users were told to log in
    # again while the real error was never surfaced.
    try:
        parsed = uuid.UUID(user_id)
    except ValueError:
        return None
    return db.query(User).filter(User.id == parsed, User.is_active).first()


def effective_scopes(user: User) -> list[str]:
    """The scopes THIS request may use.

    An API key can only ever narrow its owner's scopes, never widen them, so the
    two sets are intersected. A key with no scopes recorded is an unrestricted
    key and inherits the user's.
    """
    granted = parse_scopes(user.scopes)
    key_scopes = getattr(user, API_KEY_SCOPES, None)
    if not key_scopes:
        return granted
    return [scope for scope in granted if scope in key_scopes]


async def require_user(
    user: User | None = Depends(get_current_user),
) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def require_superuser(
    user: User = Depends(require_user),
) -> User:
    if not user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized",
        )
    # A scoped key must not carry its owner's superuser rights, or a key created
    # to be read-only is not read-only.
    if getattr(user, API_KEY_SCOPES, None):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This API key is scoped and cannot be used for administrative actions.",
        )
    return user


def require_scope(scope: str):
    async def scope_checker(
        user: User = Depends(require_user),
    ) -> User:
        scopes = effective_scopes(user)
        if scope in scopes:
            return user
        # The superuser bypass applies to the person, not to a narrowed key.
        if user.is_superuser and not getattr(user, API_KEY_SCOPES, None):
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Missing required scope: {scope}",
        )

    return scope_checker


def _check_api_key(token: str, db: Session) -> User | None:
    now = datetime.now(UTC)
    api_key = (
        db.query(ApiKey)
        .filter(
            ApiKey.key_hash == hash_token(token),
            ApiKey.is_active,
            # Expiry was stored on the model, returned by the API and shown in
            # the UI, and never checked — an expired key authenticated forever.
            or_(ApiKey.expires_at.is_(None), ApiKey.expires_at > now),
        )
        .first()
    )
    if api_key is None:
        return None

    api_key.last_used_at = now
    db.commit()

    user = db.query(User).filter(User.id == api_key.user_id, User.is_active).first()
    if user is not None:
        setattr(user, API_KEY_SCOPES, parse_scopes(api_key.scopes))
    return user
