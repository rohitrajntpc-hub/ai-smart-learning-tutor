from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status

from app.api.dependencies import CurrentUser, Db, check_origin
from app.core.config import settings
from app.core.rate_limit import rate_limit
from app.schemas.auth import DeleteAccount, ForgotPassword, Login, ProfileUpdate, Register, ResetPassword, SessionView, UserView
from app.services import auth
from app.services.email import send_password_reset

router = APIRouter(prefix="/api/auth", tags=["Authentication"], dependencies=[Depends(check_origin)])
COOKIE_NAME = "tutor_refresh"
COOKIE_PATH = "/api/auth"


def set_session(response: Response, session: tuple[SessionView, str]) -> SessionView:
    result, token = session
    response.set_cookie(
        COOKIE_NAME, token, max_age=settings.refresh_token_ttl_days * 86400,
        httponly=True, secure=settings.cookie_secure, samesite="lax", path=COOKIE_PATH,
    )
    return result


@router.post("/register", status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit("register", 12, 600))])
def register(data: Register, db: Db, response: Response) -> SessionView:
    return set_session(response, auth.register(db, data))


@router.post("/login", dependencies=[Depends(rate_limit("login", 20, 600))])
def login(data: Login, db: Db, response: Response) -> SessionView:
    return set_session(response, auth.login(db, data))


@router.post("/refresh", dependencies=[Depends(rate_limit("refresh", 60, 60))])
def refresh(db: Db, request: Request, response: Response) -> SessionView:
    return set_session(response, auth.refresh(db, request.cookies.get(COOKIE_NAME)))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(db: Db, request: Request, response: Response) -> None:
    auth.logout(db, request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, secure=settings.cookie_secure,
                           httponly=True, samesite="lax")


@router.get("/me")
def me(user: CurrentUser) -> UserView:
    return user


@router.patch("/me")
def update_profile(data: ProfileUpdate, user: CurrentUser, db: Db) -> UserView:
    return auth.update_profile(db, user.id, data)


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED,
             dependencies=[Depends(rate_limit("forgot", 8, 600))])
def forgot_password(data: ForgotPassword, db: Db, background: BackgroundTasks) -> dict[str, str]:
    token = auth.issue_reset(db, data.email)
    if token:
        background.add_task(send_password_reset, data.email, token)
    return {"message": "If an account uses that address, a reset link will arrive shortly."}


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT,
             dependencies=[Depends(rate_limit("reset", 12, 600))])
def reset_password(data: ResetPassword, db: Db) -> None:
    auth.reset_password(db, data.token, data.password)


@router.delete("/me", status_code=204, dependencies=[Depends(rate_limit("account_deletion", 8, 600))])
def delete_account(data: DeleteAccount, user: CurrentUser, db: Db, response: Response) -> None:
    auth.delete_account(db, user.id, data.password)
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, secure=settings.cookie_secure, httponly=True, samesite="lax")
