"""Authentication and profile routes: registration, login, retrieval, and profile updates."""

from datetime import date, datetime, timedelta, timezone
import hmac
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db
from backend.database_models.user_model import PasswordResetToken, User
from backend.schemas.user_schema import (
    ForgotPasswordRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserLoginRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
    UserRegisterRequest,
)
from backend.services.authentication import (
    AUTH_COOKIE_NAME,
    bearer_scheme,
    create_access_token,
    dummy_password_check,
    extract_raw_token,
    hash_password,
    hash_token,
    require_current_user,
    revoke_token,
    verify_password,
)
from backend.services.email_service import is_smtp_configured, send_password_reset_email

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def compute_age_from_birthday(birthday: Optional[date], today: Optional[date] = None) -> Optional[int]:
    """Compute current age in completed years from a user's birthday."""
    if birthday is None:
        return None
    ref = today or date.today()
    return ref.year - birthday.year - ((ref.month, ref.day) < (birthday.month, birthday.day))


def _to_profile_response(user: User) -> UserProfileResponse:
    # Always derive current age dynamically when birthday is stored so it auto-increments on birthday
    dynamic_age = (
        compute_age_from_birthday(user.birthday)
        if user.birthday is not None
        else user.age
    )
    return UserProfileResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        birthday=user.birthday,
        age=dynamic_age,
        avatar_id=user.avatar_id or "initial",
        masked_password="********",
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=(settings.APP_ENV.lower() == "production"),
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, response: Response, db: Session = Depends(get_app_db)):
    existing = (
        db.query(User)
        .filter(or_(User.username == payload.username, User.email == payload.email))
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username or email is already taken. Try signing in instead, or choose a different one.",
        )

    effective_age = (
        compute_age_from_birthday(payload.birthday)
        if payload.birthday is not None
        else payload.age
    )
    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        birthday=payload.birthday,
        age=effective_age,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.username, user.token_version or 1)
    _set_auth_cookie(response, token)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_to_profile_response(user),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLoginRequest, response: Response, db: Session = Depends(get_app_db)):
    user = (
        db.query(User)
        .filter(
            or_(
                User.username == payload.username_or_email,
                User.email == payload.username_or_email,
            )
        )
        .first()
    )
    if user is None:
        dummy_password_check(payload.password)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The username/email or password you entered is incorrect. Please check and try again.",
        )
    if not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The username/email or password you entered is incorrect. Please check and try again.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been disabled. Please contact support if you think this is a mistake.",
        )

    token = create_access_token(user.id, user.username, user.token_version or 1)
    _set_auth_cookie(response, token)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_to_profile_response(user),
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_app_db),
):
    raw_token = extract_raw_token(request, creds)
    if raw_token:
        revoke_token(raw_token, db)
    response.delete_cookie(AUTH_COOKIE_NAME, path="/")
    return {"logged_out": True}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_app_db)):
    if not is_smtp_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Password reset emails aren't set up on this server right now. "
                "Please try again later or ask an administrator to enable email delivery."
            ),
        )

    ident = payload.username_or_email.strip()
    user = (
        db.query(User)
        .filter(or_(User.username == ident, User.email == ident))
        .first()
    )

    resp = {
        "accepted": True,
        "message": "If a matching account exists, a security code has been sent to the registered email address (valid for 15 minutes).",
    }
    if user is None or not user.is_active:
        return resp

    now = datetime.now(timezone.utc)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({"used_at": now}, synchronize_session=False)

    # 8-hex-char security code (4B+ entropy) sent exclusively over email; never returned to client
    raw_code = f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_code),
            expires_at=now + timedelta(minutes=15),
            failed_attempts=0,
        )
    )
    db.commit()

    try:
        send_password_reset_email(user.email, user.username, raw_code)
    except Exception as exc:
        # Burn unused token if email delivery failed and report generic failure without leaking details
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        ).update({"used_at": datetime.now(timezone.utc)}, synchronize_session=False)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="We couldn't send the reset email right now. Please try again in a few minutes.",
        ) from exc

    return resp


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, response: Response, db: Session = Depends(get_app_db)):
    ident = payload.username_or_email.strip()
    code_clean = payload.reset_code.strip().upper()
    user = (
        db.query(User)
        .filter(or_(User.username == ident, User.email == ident))
        .first()
    )
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That security code isn't valid or has expired. Please check the code in your email or request a new one.",
        )

    now = datetime.now(timezone.utc)
    candidate_hash = hash_token(code_clean)
    token_row = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .order_by(PasswordResetToken.id.desc())
        .first()
    )
    if token_row is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That security code isn't valid or has expired. Please check the code in your email or request a new one.",
        )

    exp = token_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if now > exp:
        token_row.used_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That security code has expired. Please request a new code.",
        )

    if not hmac.compare_digest(token_row.token_hash, candidate_hash):
        token_row.failed_attempts = int(token_row.failed_attempts or 0) + 1
        if token_row.failed_attempts >= 5:
            token_row.used_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That security code doesn't match. Please double-check your email and try again.",
        )

    user.hashed_password = hash_password(payload.new_password)
    user.token_version = int(user.token_version or 1) + 1
    token_row.used_at = now
    db.commit()
    response.delete_cookie(AUTH_COOKIE_NAME, path="/")
    return {
        "reset": True,
        "message": "Your password has been updated and prior sessions signed out. You can now sign in with your new password.",
    }


@router.get("/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(require_current_user)):
    return _to_profile_response(current_user)


@router.put("/me", response_model=UserProfileResponse)
def update_me(
    payload: UserProfileUpdateRequest,
    current_user: User = Depends(require_current_user),
    db: Session = Depends(get_app_db),
):
    if payload.email is not None and payload.email != current_user.email:
        conflict = db.query(User).filter(User.email == payload.email, User.id != current_user.id).first()
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email address is already associated with another account.",
            )
        current_user.email = payload.email

    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip() or None

    if payload.avatar_id is not None:
        current_user.avatar_id = payload.avatar_id

    if "birthday" in payload.model_fields_set:
        current_user.birthday = payload.birthday
        if payload.birthday is not None:
            current_user.age = compute_age_from_birthday(payload.birthday)
        elif "age" in payload.model_fields_set:
            current_user.age = payload.age
    elif "age" in payload.model_fields_set and current_user.birthday is None:
        current_user.age = payload.age

    if payload.new_password:
        if not payload.current_password or not verify_password(
            payload.current_password, current_user.hashed_password
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is required and must match to set a new password.",
            )
        current_user.hashed_password = hash_password(payload.new_password)
        current_user.token_version = int(current_user.token_version or 1) + 1

    db.commit()
    db.refresh(current_user)
    return _to_profile_response(current_user)
