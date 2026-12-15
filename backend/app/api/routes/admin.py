from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, StrictBool
from sqlalchemy import func, select, update

from app.api.dependencies import Db, check_origin, require_admin
from app.core.errors import AppError
from app.models.admin import ContentReport, PlatformSettings
from app.models.auth import AuthSession, User
from app.models.chat import AIUsageLog, ChatMessage
from app.models.documents import Document
from app.models.flashcards import FlashcardDeck
from app.models.quizzes import QuizAttempt
from app.services.learning_progress import conflict_insert

router = APIRouter(prefix="/api/admin", tags=["Administration"], dependencies=[Depends(check_origin), Depends(require_admin)])
Page = Annotated[int, Query(ge=1, le=2000)]
PER_PAGE = 20


class AccountState(BaseModel):
    disabled: StrictBool


class Registration(BaseModel):
    registration_open: StrictBool


class ReportState(BaseModel):
    resolved: StrictBool


def page_result(db, query, page):
    rows = db.execute(query.offset((page - 1) * PER_PAGE).limit(PER_PAGE + 1)).mappings().all()
    return {"items": [dict(row) for row in rows[:PER_PAGE]], "has_more": len(rows) > PER_PAGE}


@router.get("/statistics")
def statistics(db: Db):
    return {key: db.scalar(select(func.count(model.id))) or 0 for key, model in (
        ("users", User), ("sources", Document), ("quiz_attempts", QuizAttempt), ("flashcard_decks", FlashcardDeck),
        ("ai_calls", AIUsageLog), ("reports", ContentReport),
    )}


@router.get("/users")
def users(db: Db, page: Page = 1):
    return page_result(db, select(User.id, User.email, User.role, User.created_at, User.disabled_at)
                       .order_by(User.created_at.desc(), User.id), page)


@router.patch("/users/{user_id}")
def manage_user(user_id: UUID, data: AccountState, db: Db):
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not user:
        raise AppError(404, "account_not_found", "That account is unavailable.")
    if user.role == "admin":
        raise AppError(409, "admin_account_protected", "Administrator status is managed through the local CLI.")
    now = datetime.now(UTC)
    user.disabled_at = now if data.disabled else None
    if data.disabled:
        db.execute(update(AuthSession).where(AuthSession.user_id == user.id).values(revoked_at=now))
    db.commit()
    return {"disabled": data.disabled}


@router.get("/documents")
def documents(db: Db, page: Page = 1):
    return page_result(db, select(Document.id, Document.filename, Document.source_type, Document.size_bytes,
                                  Document.status, Document.created_at).order_by(Document.created_at.desc(), Document.id), page)


@router.get("/ai-usage")
def usage(db: Db, page: Page = 1):
    return page_result(db, select(AIUsageLog.id, AIUsageLog.operation, AIUsageLog.provider, AIUsageLog.model,
                                  AIUsageLog.input_tokens, AIUsageLog.output_tokens, AIUsageLog.error_code,
                                  AIUsageLog.latency_ms, AIUsageLog.created_at).order_by(AIUsageLog.created_at.desc(), AIUsageLog.id), page)


@router.get("/reports")
def reports(db: Db, page: Page = 1, resolved: bool = False):
    return page_result(db, select(ContentReport.id, ContentReport.reason, ContentReport.created_at,
                                  ContentReport.resolved, ChatMessage.text).join(ChatMessage, ChatMessage.id == ContentReport.message_id)
                       .where(ContentReport.resolved.is_(resolved)).order_by(ContentReport.created_at.desc(), ContentReport.id), page)


@router.patch("/reports/{report_id}")
def resolve(report_id: UUID, data: ReportState, db: Db):
    report = db.get(ContentReport, report_id)
    if report is None:
        raise AppError(404, "report_not_found", "That report is unavailable.")
    report.resolved = data.resolved
    db.commit()
    return data


@router.get("/settings")
def settings(db: Db) -> Registration:
    row = db.get(PlatformSettings, 1)
    return Registration(registration_open=row.registration_open if row else True)


@router.patch("/settings")
def update_settings(data: Registration, db: Db) -> Registration:
    ins = conflict_insert(db, PlatformSettings).values(id=1, registration_open=data.registration_open)
    db.execute(ins.on_conflict_do_update(index_elements=[PlatformSettings.id],
                                         set_={"registration_open": ins.excluded.registration_open}))
    db.commit()
    return data
