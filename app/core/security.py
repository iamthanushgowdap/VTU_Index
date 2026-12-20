import hmac
from fastapi import Header, HTTPException, status
from app.core.config import get_settings


def verify_admin_access(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> str:
    """Protect administrative endpoints via X-API-Key or Bearer token."""
    settings = get_settings()
    expected = settings.ADMIN_API_KEY
    candidate = x_api_key
    if not candidate and authorization and authorization.lower().startswith("bearer "):
        candidate = authorization[7:].strip()

    if not candidate or not hmac.compare_digest(candidate, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing administrative credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return "admin"
