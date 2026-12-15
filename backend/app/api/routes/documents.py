from functools import partial
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException

from app.api.dependencies import CurrentUser, Db, check_origin
from app.core.config import settings
from app.core.errors import AppError
from app.core.rate_limit import rate_limit
from app.schemas.documents import DocumentList, DocumentView, PagePreview
from app.services import documents
from app.services.file_store import open_source

router = APIRouter(prefix="/api/documents", tags=["Documents"], dependencies=[Depends(check_origin)])


@router.get("")
def index(db: Db, user: CurrentUser, page: Annotated[int, Query(ge=1, le=2000)] = 1,
          per_page: Annotated[int, Query(ge=1, le=50)] = 12, search: Annotated[str, Query(max_length=120)] = "") -> DocumentList:
    return documents.list_documents(db, user.id, page, per_page, search.strip())


@router.post(
    "/upload", status_code=202, dependencies=[Depends(rate_limit("upload_pdf", 24, 600))],
    openapi_extra={"requestBody": {"required": True, "content": {"multipart/form-data": {
        "schema": {"type": "object", "required": ["file"], "properties": {"file": {"type": "string", "format": "binary"}}}
    }}}},
)
async def upload(request: Request, db: Db, user: CurrentUser) -> DocumentView:
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "multipart/form-data":
        raise AppError(415, "upload_type", "Send one PDF as a multipart file.")
    capacity = settings.max_pdf_bytes + 16384
    received = 0

    async def bounded_receive():
        nonlocal received
        message = await request.receive()
        received += len(message.get("body", b""))
        if received > capacity:
            raise MultiPartException("PDF size limit exceeded.")
        return message

    bounded_request = Request(request.scope, receive=bounded_receive)
    try:
        async with bounded_request.form(max_files=1, max_fields=0) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise AppError(422, "file_required", "Choose one PDF to upload.")
            return await run_in_threadpool(documents.store_pdf, db, user.id, file)
    except (HTTPException, MultiPartException) as error:
        if received > capacity:
            raise AppError(413, "pdf_too_large", f"Choose a PDF up to {settings.max_pdf_mb} MB.") from error
        raise AppError(400, "invalid_upload", "Send one valid PDF upload.") from error


@router.get("/{document_id}", response_model=DocumentView)
@router.get("/{document_id}/status", response_model=DocumentView)
def details(document_id: UUID, db: Db, user: CurrentUser):
    item = documents.document_view(db, user.id, document_id)
    result = DocumentView.model_validate(item)
    result.pages_to_review = documents.pages_to_review(db, item)
    return result


@router.get("/{document_id}/pages/{page}")
def preview(document_id: UUID, page: int, db: Db, user: CurrentUser) -> PagePreview:
    if page < 1:
        raise AppError(404, "page_not_found", "That page is unavailable.")
    return documents.page_preview(db, user.id, document_id, page)


@router.get("/{document_id}/file", response_class=StreamingResponse)
def download(document_id: UUID, db: Db, user: CurrentUser):
    document = documents.document_view(db, user.id, document_id)
    try:
        stream = open_source(documents.pdf_path(document.id))
    except FileNotFoundError as error:
        raise AppError(404, "file_not_found", "The original PDF is unavailable.") from error
    except OSError as error:
        raise AppError(503, "storage_unavailable", "The PDF is temporarily unavailable.") from error
    filename = quote(document.filename, safe="")
    return StreamingResponse(
        iter(partial(stream.read, 262144), b""), media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
        background=BackgroundTask(stream.close),
    )


@router.delete("/{document_id}", status_code=204)
def delete(document_id: UUID, db: Db, user: CurrentUser) -> Response:
    documents.queue_deletion(db, user.id, document_id)
    return Response(status_code=204)
