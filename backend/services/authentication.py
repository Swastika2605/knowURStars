"""Password hashing, JWT authentication, token revocation, and signed upload URL helpers."""

import hashlib
import hmac
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db
from backend.database_models.user_model import RevokedToken, User

bearer_scheme = HTTPBearer(auto_error=False)
AUTH_COOKIE_NAME = "knowurstars_token"
GUEST_COOKIE_NAME = "knowurstars_guest"
_LONG_PASSWORD_PREFIX = "$bcrypt-sha256$"
_DUMMY_BCRYPT_HASH = bcrypt.hashpw(b"dummy-constant-time-padding", bcrypt.gensalt()).decode("utf-8")


def hash_password(plain_password: str) -> str:
    pw_bytes = plain_password.encode("utf-8")
    if len(pw_bytes) > 72:
        # Bcrypt accepts at most 72 bytes. A versioned SHA-256 prehash keeps
        # long UTF-8 passwords distinct without relying on bcrypt truncation.
        pw_bytes = hashlib.sha256(b"knowurstars:bcrypt-sha256:v1\0" + pw_bytes).digest()
        return _LONG_PASSWORD_PREFIX + bcrypt.hashpw(pw_bytes, bcrypt.gensalt()).decode("utf-8")
    return bcrypt.hashpw(pw_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        pw_bytes = plain_password.encode("utf-8")
        if hashed_password.startswith(_LONG_PASSWORD_PREFIX):
            pw_bytes = hashlib.sha256(b"knowurstars:bcrypt-sha256:v1\0" + pw_bytes).digest()
            encoded_hash = hashed_password[len(_LONG_PASSWORD_PREFIX):]
        else:
            # Preserve legacy bcrypt hashes created by versions which silently
            # truncated inputs beyond the 72-byte bcrypt limit.
            pw_bytes = pw_bytes[:72]
            encoded_hash = hashed_password
        return bcrypt.checkpw(pw_bytes, encoded_hash.encode("utf-8"))
    except Exception:
        return False


def new_guest_session_token() -> str:
    """Generate an unguessable browser-scoped identifier for anonymous observations."""
    return secrets.token_urlsafe(32)


def get_guest_session_token(request: Request) -> Optional[str]:
    return getattr(request.state, "guest_session_token", None) or request.cookies.get(GUEST_COOKIE_NAME)


def hash_guest_session_token(token: Optional[str]) -> Optional[str]:
    if not token:
        return None
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def dummy_password_check(plain_password: str) -> None:
    """Burn constant bcrypt work when an account does not exist to prevent timing enumeration."""
    verify_password(plain_password, _DUMMY_BCRYPT_HASH)


def create_access_token(user_id: int, username: str, token_version: int = 1) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "username": username,
        "tv": int(token_version),
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def revoke_token(token: str, db: Session) -> None:
    th = hash_token(token)
    if not db.query(RevokedToken).filter(RevokedToken.token_hash == th).first():
        db.add(RevokedToken(token_hash=th))
        db.commit()


def extract_raw_token(
    request: Optional[Request],
    creds: Optional[HTTPAuthorizationCredentials],
) -> Optional[str]:
    if creds is not None and creds.credentials:
        return creds.credentials
    if request is not None:
        return request.cookies.get(AUTH_COOKIE_NAME)
    return None


def get_current_user_optional(
    request: Request,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_app_db),
) -> Optional[User]:
    raw_token = extract_raw_token(request, creds)
    if not raw_token:
        return None
    try:
        payload = jwt.decode(
            raw_token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        user_id = int(payload.get("sub", 0))
        token_version = payload.get("tv")
        if token_version is not None:
            token_version = int(token_version)
    except (jwt.InvalidTokenError, TypeError, ValueError):
        return None
    if user_id <= 0:
        return None

    th = hash_token(raw_token)
    if db.query(RevokedToken).filter(RevokedToken.token_hash == th).first() is not None:
        return None

    user = db.get(User, user_id)
    if user is None:
        return None
    if token_version is not None and token_version != int(user.token_version or 1):
        return None
    return user


def require_current_user(
    user: Optional[User] = Depends(get_current_user_optional),
) -> User:
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def assert_observation_access(
    obs, current_user: Optional[User], guest_session_hash: Optional[str] = None
) -> None:
    """Enforce user ownership or same-browser guest-session access."""
    if obs.user_id is not None:
        if current_user is None or obs.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this observation.",
            )
    elif (
        not obs.guest_session_hash
        or not guest_session_hash
        or not hmac.compare_digest(obs.guest_session_hash, guest_session_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this guest observation.",
        )


def sign_upload_url(path_str: Optional[str], user_id: Optional[int], ttl_sec: int = 3600) -> Optional[str]:
    """Attach a short-lived HMAC signature for user-owned observation images."""
    if not path_str or user_id is None:
        return path_str
    clean_path = path_str.split("?", 1)[0]
    exp = int(time.time()) + ttl_sec
    msg = f"{clean_path}:{user_id}:{exp}".encode("utf-8")
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"{clean_path}?exp={exp}&sig={sig}"


def verify_upload_signature(clean_path: str, user_id: Optional[int], exp: Optional[int], sig: Optional[str]) -> bool:
    if user_id is None or exp is None or not sig:
        return False
    if int(time.time()) > int(exp):
        return False
    msg = f"{clean_path}:{user_id}:{int(exp)}".encode("utf-8")
    expected = hmac.new(settings.SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)
