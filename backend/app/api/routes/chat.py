import json
from typing import Annotated
from pydantic import BaseModel, StringConstraints, ValidationError
from sqlalchemy import select
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError

from app.api.uploads import bounded_form, form_file
from app.core.errors import AppError
from app.models.admin import ContentReport
from app.models.chat import ChatMessage
from app.models.indexing import DocumentIndexJob
from app.services.documents import document_view
from app.services.vision import image_data, vision_provider
from app.api.dependencies import CurrentUser, Db, check_origin
from app.core.rate_limit import rate_limit
from app.schemas.chat import Conversation, Feedback, SendQuestion, SessionList, SessionTitle, SessionView, SourceList, SourceView, Turn, TutorStatus
from app.services import chat
from app.services.ai_providers import chat_provider, embedding_spec
from app.services.indexing import retry_source, source_status

router = APIRouter(prefix="/api/chat", tags=["AI Tutor"], dependencies=[Depends(check_origin)])


@router.get("/status")
def status(user: CurrentUser) -> TutorStatus:
    source = chat_provider()
    return TutorStatus(tutor_available=source is not None, retrieval_available=embedding_spec() is not None,
                       vision_available=vision_provider() is not None, backup_available=bool(source and source.backup))


@router.get("/sources")
def sources(db: Db, user: CurrentUser, page: Annotated[int, Query(ge=1, le=2000)] = 1,
            search: Annotated[str, Query(max_length=120)] = "") -> SourceList:
    return chat.list_sources(db, user.id, page, search.strip())


@router.get("/sources/{document_id}")
def source_detail(document_id: UUID, db: Db, user: CurrentUser) -> SourceView:
    doc = document_view(db, user.id, document_id)
    return source_status(doc, db.get(DocumentIndexJob, doc.id), embedding_spec())


@router.post("/sources/{document_id}/retry", dependencies=[Depends(rate_limit("index_retry", 20, 600))])
def retry_index(document_id: UUID, db: Db, user: CurrentUser) -> SourceView:
    return retry_source(db, user.id, document_id, embedding_spec())


@router.post("/sessions", status_code=201)
def create(data: SessionTitle, db: Db, user: CurrentUser) -> SessionView:
    return chat.create_session(db, user.id, data.title)


@router.get("/sessions")
def index(db: Db, user: CurrentUser, page: Annotated[int, Query(ge=1, le=2000)] = 1,
          per_page: Annotated[int, Query(ge=1, le=60)] = 25) -> SessionList:
    return chat.list_sessions(db, user.id, page, per_page)


@router.get("/sessions/{session_id}")
def detail(session_id: UUID, db: Db, user: CurrentUser, before: Annotated[int | None, Query(ge=1)] = None,
           limit: Annotated[int, Query(ge=1, le=100)] = 40) -> Conversation:
    return chat.conversation(db, user.id, session_id, before, limit)


@router.patch("/sessions/{session_id}")
def rename(session_id: UUID, data: SessionTitle, db: Db, user: CurrentUser) -> SessionView:
    return chat.rename_session(db, user.id, session_id, data.title)


@router.delete("/sessions/{session_id}", status_code=204)
def delete(session_id: UUID, db: Db, user: CurrentUser) -> Response:
    chat.delete_session(db, user.id, session_id)
    return Response(status_code=204)


MAX_QUESTION_BODY = 64 * 1024
limit_text = rate_limit("tutor_answer", 35, 600)
limit_image = rate_limit("image_question", 20, 600)
message_body = {"required": True, "content": {
    "application/json": {"schema": SendQuestion.model_json_schema()},
    "multipart/form-data": {"schema": {
        "type": "object", "required": ["question", "file"], "properties": {
            "question": {"type": "string", "description": "JSON question and tutor preferences."},
            "file": {"type": "string", "format": "binary", "description": "JPEG, PNG, or WebP."},
        },
    }},
}}


@router.post("/sessions/{session_id}/messages", status_code=201, openapi_extra={"requestBody": message_body})
async def send(session_id: UUID, request: Request, db: Db, user: CurrentUser) -> Turn:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() == "multipart/form-data":
        limit_image(request)
        return await answer_image(session_id, request, db, user)
    limit_text(request)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_QUESTION_BODY:
            raise AppError(413, "question_too_large", "Shorten your question and try again.")
        body.extend(chunk)
    try:
        data = json.loads(body)
        question = SendQuestion.model_validate(data)
    except ValidationError as error:
        raise RequestValidationError([{**item, "loc": ("body", *item["loc"])} for item in error.errors()]) from error
    except ValueError as error:
        raise RequestValidationError([{"loc": ("body",), "msg": "Enter a valid JSON question."}]) from error
    return await run_in_threadpool(chat.answer_question, db, user.id, session_id, question)


@router.post("/sessions/{session_id}/images", status_code=201, dependencies=[Depends(limit_image)])
async def send_image(session_id: UUID, request: Request, db: Db, user: CurrentUser) -> Turn:
    return await answer_image(session_id, request, db, user)


async def answer_image(session_id: UUID, request: Request, db: Db, user: CurrentUser) -> Turn:
    limit = 8 * 1024 * 1024
    async with bounded_form(request, limit, fields=1) as form:
        try:
            question = SendQuestion.model_validate_json(str(form.get("question", "")))
        except ValueError as error:
            raise AppError(422, "invalid_image_question", "Enter a valid question for the image.") from error
        raw = await form_file(form, limit).read()
    def execute():
        return chat.answer_question(db, user.id, session_id, question, image_data(raw))
    return await run_in_threadpool(execute)


@router.patch("/sessions/{session_id}/messages/{message_id}/feedback", status_code=204)
def feedback(session_id: UUID, message_id: UUID, data: Feedback, db: Db, user: CurrentUser) -> Response:
    chat.save_feedback(db, user.id, session_id, message_id, data.rating)
    return Response(status_code=204)


class AnswerReport(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


@router.post("/sessions/{session_id}/messages/{message_id}/report", status_code=204,
             dependencies=[Depends(rate_limit("answer_report", 20, 600))])
def report_answer(session_id: UUID, message_id: UUID, data: AnswerReport, db: Db, user: CurrentUser) -> Response:
    chat.get_session(db, user.id, session_id, lock=True)
    message = db.scalar(select(ChatMessage.id).where(ChatMessage.id == message_id, ChatMessage.session_id == session_id,
                                                     ChatMessage.role == "assistant"))
    if message is None:
        raise AppError(404, "answer_not_found", "That answer is unavailable.")
    existing = db.scalar(select(ContentReport.id).where(ContentReport.message_id == message_id))
    if existing is None:
        db.add(ContentReport(message_id=message_id, user_id=user.id, reason=data.reason))
        db.commit()
    return Response(status_code=204)
