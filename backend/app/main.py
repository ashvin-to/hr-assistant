"""FastAPI application factory: health, cookie auth, and chat.

There is intentionally no endpoint that accepts an employee id; identity
comes only from the JWT-cookie session dependency.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api import auth, chat, health
from app.config import get_settings
from app.rate_limit import RateLimiter

# Chat/login bodies are tiny by schema (≤500-char message); anything far
# larger is rejected before parsing instead of being buffered into memory.
MAX_BODY_BYTES = 8192
_BODY_LIMITED_PATHS = ("/chat", "/auth/login")


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method.upper() == "POST" and request.url.path in _BODY_LIMITED_PATHS:
            raw = request.headers.get("content-length")
            if raw is not None:
                try:
                    too_large = int(raw) > MAX_BODY_BYTES
                except ValueError:
                    too_large = False
                if too_large:
                    return JSONResponse({"detail": "Request body too large"}, status_code=413)
        return await call_next(request)


def create_app() -> FastAPI:
    settings = get_settings()  # fail fast on missing/weak JWT_SECRET at startup
    app = FastAPI(title="Acme Software — Employee HR Assistant", version="0.1.0")
    app.state.rate_limiter = RateLimiter(
        limit_per_window=settings.chat_rate_limit_per_minute, window_seconds=60.0
    )
    app.state.login_attempt_limiter = RateLimiter(
        limit_per_window=settings.login_rate_limit_per_minute, window_seconds=60.0
    )
    app.state.login_ip_limiter = RateLimiter(
        limit_per_window=settings.login_ip_rate_limit_per_minute, window_seconds=60.0
    )
    app.add_middleware(BodySizeLimitMiddleware)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(chat.router)
    return app


app = create_app()
