import logging
from datetime import UTC, datetime
from pathlib import Path
from unicodedata import category
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.core.config import ROOT, settings
from app.core.errors import AppError
from app.models.documents import Document, DocumentChunk, IngestionJob
from app.services.file_store import drop_local_copy, publish, remove_source
from app.schemas.documents import DocumentList, DocumentView, PagePreview

logger = logging.getLogger(__name__)


def source_path(document_id: UUID, source_type: str) -> Path:
    extension = {"pdf": ".pdf", "youtube": ".vtt", "video": ".lecture"}[source_type]
    return ROOT / settings.storage_dir / (document_id.hex + extension)


def pdf_path(document_id: UUID) -> Path:
    return source_path(document_id, "pdf")


def document_view(db: Session, owner_id: UUID, document_id: UUID) -> Document:
    document = db.scalar(select(Document).where(
        Document.id == document_id, Document.owner_id == owner_id, Document.status != "deleting",
    ))
    if document is None:
        raise AppError(404, "document_not_found", "That document is unavailable.")
    return document


def list_documents(db: Session, owner_id: UUID, page: int, per_page: int, search: str) -> DocumentList:
    query = select(Document).where(Document.owner_id == owner_id, Document.status != "deleting", Document.source_type == "pdf")
    if search:
        query = query.where(Document.filename.icontains(search, autoescape=True))
    data = list(db.scalars(query.order_by(Document.created_at.desc(), Document.id.desc())
                           .offset((page - 1) * per_page).limit(per_page + 1)))
    return DocumentList(items=[DocumentView.model_validate(item) for item in data[:per_page]],
                        page=page, has_more=len(data) > per_page, max_bytes=settings.max_pdf_bytes)


def store_pdf(db: Session, owner_id: UUID, upload: UploadFile) -> DocumentView:
    name = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(char for char in name if not category(char).startswith("C")).strip()
    if not name.lower().endswith(".pdf") or upload.content_type not in {"application/pdf", "application/octet-stream"}:
        raise AppError(415, "invalid_pdf_type", "Choose a PDF file.")
    if upload.size is not None and upload.size > settings.max_pdf_bytes:
        raise AppError(413, "pdf_too_large", f"Choose a PDF up to {settings.max_pdf_mb} MB.")
    if upload.file.read(5) != b"%PDF-":
        raise AppError(415, "invalid_pdf_type", "The file does not have a valid PDF header.")
    upload.file.seek(0)
    document_id = uuid4()
    target = pdf_path(document_id)
    staging = target.with_suffix(".part")
    stored = False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        with staging.open("xb") as output:
            while data := upload.file.read(262144):
                size += len(data)
                if size > settings.max_pdf_bytes:
                    raise AppError(413, "pdf_too_large", f"Choose a PDF up to {settings.max_pdf_mb} MB.")
                output.write(data)
        staging.replace(target)
        publish(target)
        document = Document(id=document_id, owner_id=owner_id, filename=name[:236].rstrip() + ".pdf"
                            if len(name) > 240 else name, size_bytes=size)
        db.add(document)
        db.flush()
        db.add(IngestionJob(document_id=document_id, available_at=datetime.now(UTC)))
        result = DocumentView.model_validate(document)
        db.commit()
        stored = True
        drop_local_copy(target)
        return result
    except OSError as error:
        raise AppError(503, "storage_unavailable", "The file could not be saved. Try again shortly.") from error
    finally:
        if not stored:
            for file in (staging, target):
                try:
                    if file == target:
                        remove_source(file)
                    else:
                        file.unlink(missing_ok=True)
                except OSError:
                    logger.warning("Upload cleanup failed for document %s.", document_id)


def page_preview(db: Session, owner_id: UUID, document_id: UUID, page: int) -> PagePreview:
    document = document_view(db, owner_id, document_id)
    if document.status != "ready":
        raise AppError(409, "document_not_ready", "The preview becomes available after processing.")
    if document.page_count is None or page > document.page_count:
        raise AppError(404, "page_not_found", "That page is unavailable.")
    chunks = list(db.scalars(select(DocumentChunk.content).where(
        DocumentChunk.document_id == document_id, DocumentChunk.page_number == page,
    ).order_by(DocumentChunk.position).limit(2)))
    return PagePreview(page_number=page, text=chunks[0] if chunks else "", truncated=len(chunks) > 1)


def pages_to_review(db: Session, document: Document) -> list[int] | None:
    if not document.pages_without_text or not document.page_count:
        return None
    searchable = set(db.scalars(select(DocumentChunk.page_number).where(
        DocumentChunk.document_id == document.id,
    ).distinct()))
    return [page for page in range(1, document.page_count + 1) if page not in searchable]


def queue_deletion(db: Session, owner_id: UUID, document_id: UUID) -> None:
    document = db.scalar(select(Document).where(
        Document.id == document_id, Document.owner_id == owner_id,
    ).with_for_update())
    if document is None:
        raise AppError(404, "document_not_found", "That document is unavailable.")
    if document.status != "deleting":
        job = db.get(IngestionJob, document_id)
        if job is None:
            job = IngestionJob(document_id=document_id)
            db.add(job)
        document.status = "deleting"
        job.available_at = datetime.now(UTC)
        job.lease_id = None
        job.attempts = 0
        job.captions_text = None
    db.commit()
