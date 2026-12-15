import logging
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import Db, require_admin
from app.api.routes.auth import router as auth_router
from app.api.routes.documents import router as documents_router
from app.api.routes.chat import router as chat_router
from app.api.routes.quizzes import router as quiz_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.roadmap import router as roadmap_router
from app.api.routes.flashcards import router as flashcard_router
from app.api.routes.voice import router as voice_router
from app.api.routes.live_voice import router as live_voice_router
from app.api.routes.videos import router as video_router
from app.api.routes.admin import router as admin_router
from app.core.config import settings
from app.core.errors import AppError
from app.schemas.auth import UserView

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ = settings.signing_key
    yield


def error_response(request: Request, status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={
        "error": {"code": code, "message": message, "request_id": request.state.request_id, **extra}
    })


app = FastAPI(title="AI Smart Learning Tutor", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(quiz_router)
app.include_router(analytics_router)
app.include_router(roadmap_router)
app.include_router(flashcard_router)
app.include_router(voice_router)
app.include_router(live_voice_router)
app.include_router(video_router)
app.include_router(admin_router)


@app.middleware("http")
async def response_headers(request: Request, call_next):
    request.state.request_id = uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True,
    allow_methods=["GET", "HEAD", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Range"], expose_headers=["X-Request-ID", "Accept-Ranges", "Content-Range"],
)


@app.exception_handler(AppError)
async def application_error(request: Request, error: AppError):
    return error_response(request, error.status, error.code, error.message)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    fields = [{"field": ".".join(map(str, item["loc"])), "message": item["msg"]} for item in error.errors()]
    return error_response(request, 422, "validation_error", "Check the highlighted fields.", fields=fields)


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, error: SQLAlchemyError):
    root = getattr(error, "orig", None)
    logger.error("Database request failed (%s, SQLSTATE %s). Request ID: %s",
                 type(root or error).__name__, getattr(root, "sqlstate", None), request.state.request_id)
    return error_response(request, 503, "database_unavailable", "The database is unavailable. Try again shortly.")


@app.get("/health")
def health(db: Db):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/admin/access", tags=["Administration"])
def admin_access(user: UserView = Depends(require_admin)):
    return {"role": user.role}
