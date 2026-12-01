import uuid
from datetime import UTC, datetime, timedelta

from app.api.v1.auth.dependencies import require_user
from app.core.auth import (
    REFRESH_TOKEN_EXPIRE_DAYS,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    generate_api_key,
    hash_password,
    hash_token,
    parse_scopes,
    serialize_scopes,
    verify_password,
)
from app.core.auth_schemas import (
    ApiKeyCreatedResponse,
    ApiKeyCreateRequest,
    ApiKeyResponse,
    ChangePasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.core.config import settings
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.auth import ApiKey, User
from app.infrastructure.db.models.auth import Session as SessionModel
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    # Checked before the duplicate lookup, deliberately. An uninvited caller is
    # refused whether or not the address already exists, so this endpoint cannot
    # be used to find out who has an account here.
    if body.email.strip().lower() not in settings.invited_emails:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Registration is by invitation only. Accounts are created from "
                "REGISTRATION_ALLOWLIST, which is empty unless an operator sets it."
            ),
        )
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    user = User(
        email=body.email,
        display_name=body.display_name,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _create_token_response(user, request, db)


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == body.email, User.is_active).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return _create_token_response(user, request, db)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    body: RefreshRequest,
    db: Session = Depends(get_db),
):
    payload = decode_refresh_token(body.refresh_token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )
    token_hash = hash_token(body.refresh_token)
    session = (
        db.query(SessionModel)
        .filter(
            SessionModel.refresh_token_hash == token_hash,
            SessionModel.revoked_at.is_(None),
            SessionModel.expires_at > datetime.now(UTC),
        )
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or revoked"
        )
    user = db.query(User).filter(User.id == session.user_id, User.is_active).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    session.revoked_at = datetime.now(UTC)
    new_refresh_token = create_refresh_token(str(user.id))
    new_session = SessionModel(
        user_id=user.id,
        refresh_token_hash=hash_token(new_refresh_token),
        expires_at=datetime.now(UTC) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(new_session)
    db.commit()
    user_scopes = parse_scopes(user.scopes)
    access_token = create_access_token(str(user.id), user_scopes)
    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    body: RefreshRequest | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Revoke the caller's session.

    With a refresh token, revoke that one session. Without, revoke all of them.
    The old behaviour — revoke only if a token was supplied, otherwise do nothing
    — meant the frontend's own logout, which sends no body, left the refresh
    token valid for its full thirty days. Logging out has to actually log you
    out, so the no-body case now signs the user out everywhere.
    """
    query = db.query(SessionModel).filter(
        SessionModel.user_id == user.id,
        SessionModel.revoked_at.is_(None),
    )
    if body and body.refresh_token:
        query = query.filter(SessionModel.refresh_token_hash == hash_token(body.refresh_token))
    query.update({"revoked_at": datetime.now(UTC)})
    db.commit()


@router.get("/me", response_model=UserResponse)
def get_me(
    user: User = Depends(require_user),
):
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        is_active=user.is_active,
        is_superuser=user.is_superuser,
        scopes=parse_scopes(user.scopes),
        created_at=user.created_at,
    )


@router.put("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect"
        )
    user.password_hash = hash_password(body.new_password)
    # Changing a password is how someone responds to a credential they think is
    # compromised, so every existing session goes with it. Leaving them live
    # means the new password changes nothing for whoever already had the old one.
    db.query(SessionModel).filter(
        SessionModel.user_id == user.id,
        SessionModel.revoked_at.is_(None),
    ).update({"revoked_at": datetime.now(UTC)})
    db.commit()


@router.get("/api-keys", response_model=list[ApiKeyResponse])
def list_api_keys(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    keys = (
        db.query(ApiKey).filter(ApiKey.user_id == user.id).order_by(ApiKey.created_at.desc()).all()
    )
    return [_api_key_to_response(k) for k in keys]


@router.post("/api-keys", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_api_key(
    body: ApiKeyCreateRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    raw_key, key_hash, prefix = generate_api_key()
    api_key = ApiKey(
        user_id=user.id,
        key_prefix=prefix,
        key_hash=key_hash,
        name=body.name,
        scopes=serialize_scopes(body.scopes),
        expires_at=(
            datetime.now(UTC) + timedelta(days=body.expires_in_days)
            if body.expires_in_days
            else None
        ),
    )
    db.add(api_key)
    db.commit()
    db.refresh(api_key)
    resp = _api_key_to_response(api_key)
    return ApiKeyCreatedResponse(**resp.model_dump(), raw_key=raw_key)


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_api_key(
    key_id: uuid.UUID,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    api_key = db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.user_id == user.id).first()
    if not api_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    db.delete(api_key)
    db.commit()


def _create_token_response(
    user: User, request: Request | None, db: Session, existing_refresh_hash: str | None = None
) -> TokenResponse:
    user_scopes = parse_scopes(user.scopes)
    access_token = create_access_token(str(user.id), user_scopes)
    refresh_token = create_refresh_token(str(user.id))

    if existing_refresh_hash is None:
        session = SessionModel(
            user_id=user.id,
            refresh_token_hash=hash_token(refresh_token),
            user_agent=request.headers.get("user-agent", "")[:500] if request else None,
            ip_address=request.client.host if request and request.client else None,
            expires_at=datetime.now(UTC) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        )
        db.add(session)
        db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


def _api_key_to_response(k: ApiKey) -> ApiKeyResponse:
    return ApiKeyResponse(
        id=k.id,
        name=k.name,
        key_prefix=k.key_prefix,
        scopes=parse_scopes(k.scopes),
        is_active=k.is_active,
        last_used_at=k.last_used_at,
        expires_at=k.expires_at,
        created_at=k.created_at,
    )
