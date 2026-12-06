"""CSRF / Origin protection for cookie-authenticated state-changing requests.

Cookies are the credential, so a cross-site POST could otherwise ride them.
Modern browsers always send ``Origin`` on POSTs; SameSite=Lax (set on the
cookie) is the first line of defence and this check is the second:

- Mutating method + ``Origin`` present  -> origin must be allow-listed.
- Mutating method + no ``Origin``/``Referer`` but a session cookie present
  -> rejected (a browser-driven request would have sent one; a bare
  cookie-bearing request is not trusted).
- Mutating method + no origin + no cookie (e.g. the login POST itself from a
  non-browser client, or curl) -> allowed; a *browser* cross-site form post
  always carries an Origin and is caught by the first rule.

Safe methods (GET/HEAD/OPTIONS) are never blocked by this guard.
"""

from urllib.parse import urlparse

from fastapi import HTTPException, Request, status

from app.config import get_settings
from app.security import COOKIE_NAME

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _origin_of(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return None


def require_trusted_origin(request: Request) -> None:
    if request.method.upper() in _SAFE_METHODS:
        return

    allowed = get_settings().allowed_origins
    origin = request.headers.get("origin") or None
    if origin is None:
        referer = request.headers.get("referer")
        origin = _origin_of(referer) if referer else None

    if origin is not None:
        if origin.rstrip("/") not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Cross-origin request rejected"
            )
        return

    if request.cookies.get(COOKIE_NAME):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Cross-origin request rejected"
        )
