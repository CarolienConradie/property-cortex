import uuid

from app.core.auth import decode_access_token, hash_token, parse_scopes
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.auth import ApiKey, User
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    if credentials is None:
        return None
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        api_key = _check_api_key(credentials.credentials, db)
        return api_key
    user_id = payload.get("sub")
    if user_id is None:
        return None
    try:
        user = db.query(User).filter(User.id == uuid.UUID(user_id), User.is_active).first()
        return user
    except (ValueError, Exception):
        return None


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
    return user


def require_scope(scope: str):
    async def scope_checker(
        user: User = Depends(require_user),
    ) -> User:
        user_scopes = parse_scopes(user.scopes)
        if scope not in user_scopes and not user.is_superuser:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required scope: {scope}",
            )
        return user

    return scope_checker


def _check_api_key(token: str, db: Session) -> User | None:
    token_hash = hash_token(token)
    api_key = (
        db.query(ApiKey)
        .filter(
            ApiKey.key_hash == token_hash,
            ApiKey.is_active,
        )
        .first()
    )
    if api_key is None:
        return None
    from datetime import UTC, datetime

    api_key.last_used_at = datetime.now(UTC)
    db.commit()
    return db.query(User).filter(User.id == api_key.user_id, User.is_active).first()
