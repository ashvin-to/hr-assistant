"""Login / logout / session introspection.

Cookie attributes: HttpOnly (invisible to JS), SameSite=Lax (not sent on
cross-site POSTs), Secure only when COOKIE_SECURE=true (HTTPS deployments;
local http development needs false). State-changing routes additionally
run the Origin/CSRF guard.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.requests import Request
from sqlalchemy.orm import Session

from app import repositories
from app.config import get_settings
from app.csrf import require_trusted_origin
from app.db import get_db
from app.models import Employee
from app.schemas import EmployeeProfileDTO, LoginRequest
from app.rate_limit import RateLimiter
from app.security import COOKIE_NAME, create_access_token, get_current_employee, verify_password_or_dummy
from app.services import facts

router = APIRouter(prefix="/auth", tags=["auth"])


def get_login_attempt_limiter(request: Request) -> RateLimiter:
    return request.app.state.login_attempt_limiter


def get_login_ip_limiter(request: Request) -> RateLimiter:
    return request.app.state.login_ip_limiter


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


@router.post("/login", response_model=EmployeeProfileDTO)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    attempt_limiter: RateLimiter = Depends(get_login_attempt_limiter),
    ip_limiter: RateLimiter = Depends(get_login_ip_limiter),
) -> EmployeeProfileDTO:
    require_trusted_origin(request)

    # Login throttling: per (IP, email) and per-IP sliding windows,
    # checked before any credential work. Peer IP only — X-Forwarded-For is
    # not trusted (documented limitation behind proxies).
    client_ip = request.client.host if request.client else "unknown"
    for limiter, key in (
        (attempt_limiter, f"{client_ip}:{payload.email}"),
        (ip_limiter, client_ip),
    ):
        retry_after = limiter.check(key)
        if retry_after is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many sign-in attempts. Please wait a moment and try again.",
                headers={"Retry-After": str(int(retry_after) + 1)},
            )

    employee = repositories.get_employee_by_email(db, payload.email)
    # Uniform failure: unknown email, wrong password and inactive account
    # are indistinguishable to the caller — in body AND in timing (exactly
    # one Argon2id verify runs on every path via the dummy hash).
    password_ok = verify_password_or_dummy(
        payload.password, employee.password_hash if employee is not None else None
    )
    if employee is None or not employee.is_active or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials"
        )
    _set_session_cookie(response, create_access_token(employee.id))
    profile = repositories.get_my_profile(db, employee.id)
    assert profile is not None
    return facts.to_profile_dto(profile)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request) -> Response:
    require_trusted_origin(request)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(key=COOKIE_NAME, path="/", httponly=True, samesite="lax")
    return response


@router.get("/me", response_model=EmployeeProfileDTO)
def me(
    db: Session = Depends(get_db), employee: Employee = Depends(get_current_employee)
) -> EmployeeProfileDTO:
    profile = repositories.get_my_profile(db, employee.id)
    assert profile is not None
    return facts.to_profile_dto(profile)
