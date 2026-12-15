from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import read_access_token
from app.db.session import get_db
from app.schemas.auth import UserView
from app.services.auth import active_user

Db = Annotated[Session, Depends(get_db)]
bearer = HTTPBearer(auto_error=False)


def check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in settings.allowed_origins:
        raise AppError(403, "origin_denied", "This request origin is not allowed.")


def authenticated_user(
    db: Db, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UserView:
    if credentials is not None:
        try:
            user_id, session_id = read_access_token(credentials.credentials)
        except (InvalidTokenError, ValueError, TypeError):
            pass
        else:
            return active_user(db, user_id, session_id)
    raise AppError(401, "session_expired", "Please sign in again.")


CurrentUser = Annotated[UserView, Depends(authenticated_user)]


def require_admin(user: CurrentUser) -> UserView:
    if user.role != "admin":
        raise AppError(403, "admin_required", "An administrator account is required.")
    return user
