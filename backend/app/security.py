"""Password hashing (Argon2id), JWT session tokens, and the auth dependency.

The JWT carries only the internal employee id (``sub``) plus timestamps.
Identity is never trusted from the token alone: every authenticated request
reloads the employee from the DB and rejects missing/inactive accounts.
"""

from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app import repositories
from app.config import get_settings
from app.db import get_db
from app.models import Employee

COOKIE_NAME = "access_token"

# Tokens are only valid for this issuer/audience pair (hardening):
# a token minted for another purpose/service fails validation even if the
# signing secret were shared.
TOKEN_ISSUER = "acme-hr-assistant"
TOKEN_AUDIENCE = "acme-hr-api"

# Argon2id (the default type in argon2-cffi) with OWASP-scale parameters.
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65_536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# Precomputed dummy Argon2id hash: login always performs exactly one verify,
# including for unknown/inactive accounts, so response timing does not reveal
# whether an email exists.
_DUMMY_HASH = _password_hasher.hash("dummy-password-for-timing-equalization")


def verify_password_or_dummy(password: str, password_hash: str | None) -> bool:
    return verify_password(password, password_hash or _DUMMY_HASH)


def create_access_token(employee_id: int) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(employee_id),
        "iss": TOKEN_ISSUER,
        "aud": TOKEN_AUDIENCE,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def _decode_employee_id(token: str) -> int:
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],  # algorithm pinned by the server, never taken from the token
        audience=TOKEN_AUDIENCE,
        issuer=TOKEN_ISSUER,
        options={"require": ["exp", "iat", "sub", "iss", "aud"]},
    )
    employee_id = int(payload["sub"])
    return employee_id


def get_current_employee(
    request: Request, db: Session = Depends(get_db)
) -> Employee:
    """Resolve the authenticated employee from the cookie, then from the DB.

    Uniform 401 for missing/invalid/expired token and for missing/inactive
    employees, so responses never reveal whether an account exists.
    """
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        employee_id = _decode_employee_id(token)
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated") from None

    employee = repositories.get_employee_by_id(db, employee_id)
    if employee is None or not employee.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return employee
