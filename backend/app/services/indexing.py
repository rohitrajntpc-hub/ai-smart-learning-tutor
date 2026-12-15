import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID, uuid4

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.documents import Document, DocumentChunk
from app.models.indexing import DocumentIndexJob
from app.schemas.chat import SourceView
from app.services.ai_providers import EmbeddingSpec, embed
from app.services.ai_usage import record

logger = logging.getLogger(__name__)
LEASE_SECONDS = 300
BATCH_SIZE = 32
ATTEMPTS = 3


@dataclass(frozen=True)
class IndexClaim:
    document_id: UUID
    owner_id: UUID
    lease_id: UUID
    embedding_key: str


def source_status(document: Document, job: DocumentIndexJob | None, spec: EmbeddingSpec | None) -> SourceView:
    if document.status == "failed":
        status = "failed"
    elif document.status != "ready":
        status = "extracting"
    elif spec is None:
        status = "unavailable"
    elif document.embedding_key == spec.key:
        status = "ready"
    elif job is None or job.embedding_key != spec.key:
        status = "queued"
    elif job.error_message:
        status = "error"
    elif job.lease_id:
        status = "indexing"
    else:
        status = "queued"
    return SourceView(id=document.id, filename=document.filename, index_status=status)


def retry_source(db: Session, owner_id: UUID, document_id: UUID, spec: EmbeddingSpec | None) -> SourceView:
    document = db.scalar(select(Document).where(
        Document.id == document_id, Document.owner_id == owner_id, Document.status != "deleting",
    ).with_for_update())
    if document is None:
        raise AppError(404, "document_not_found", "That document is unavailable.")
    job = db.get(DocumentIndexJob, document_id)
    view = source_status(document, job, spec)
    if view.index_status != "error" or job is None:
        return view
    job.error_message = None
    job.attempts = 0
    job.available_at = datetime.now(UTC)
    result = source_status(document, job, spec)
    db.commit()
    return result


def claim_index(db: Session, spec: EmbeddingSpec) -> IndexClaim | None:
    now = datetime.now(UTC)
    selected = db.scalar(select(Document).outerjoin(DocumentIndexJob).where(
        Document.status == "ready",
        or_(Document.embedding_key.is_(None), Document.embedding_key != spec.key),
        or_(DocumentIndexJob.document_id.is_(None), DocumentIndexJob.embedding_key != spec.key,
            (DocumentIndexJob.error_message.is_(None)) & (DocumentIndexJob.available_at <= now)),
    ).order_by(Document.created_at, Document.id).limit(1).with_for_update(of=Document, skip_locked=True))
    if selected is None:
        return None
    job = db.get(DocumentIndexJob, selected.id)
    if job is None:
        job = DocumentIndexJob(document_id=selected.id, embedding_key=spec.key, attempts=0, available_at=now)
        db.add(job)
    elif job.embedding_key != spec.key:
        job.embedding_key = spec.key
        job.attempts = 0
        job.error_message = None
    elif job.error_message or job.available_at.replace(tzinfo=UTC) > now:
        return None
    if job.attempts >= ATTEMPTS:
        job.lease_id = None
        job.error_message = "Indexing stopped after several attempts."
        db.commit()
        return None
    lease = uuid4()
    job.attempts += 1
    job.lease_id = lease
    job.available_at = now + timedelta(seconds=LEASE_SECONDS)
    claim = IndexClaim(selected.id, selected.owner_id, lease, spec.key)
    db.commit()
    return claim


def locked_job(db: Session, claim: IndexClaim) -> tuple[Document, DocumentIndexJob] | None:
    document = db.scalar(select(Document).where(
        Document.id == claim.document_id, Document.status == "ready",
    ).with_for_update())
    if document is None:
        return None
    job = db.get(DocumentIndexJob, claim.document_id)
    if job is None or job.lease_id != claim.lease_id or job.embedding_key != claim.embedding_key:
        return None
    return document, job


def renew_lease(db: Session, claim: IndexClaim) -> bool:
    active = locked_job(db, claim)
    if active is None:
        return False
    active[1].available_at = datetime.now(UTC) + timedelta(seconds=LEASE_SECONDS)
    db.commit()
    return True


def index_document(db: Session, spec: EmbeddingSpec, claim: IndexClaim) -> None:
    chunks = db.execute(select(DocumentChunk.id, DocumentChunk.content).where(
        DocumentChunk.document_id == claim.document_id,
    ).order_by(DocumentChunk.page_number, DocumentChunk.position)).all()
    db.rollback()
    started = monotonic()
    vectors: list[dict] = []
    try:
        for offset in range(0, len(chunks), BATCH_SIZE):
            batch = chunks[offset:offset + BATCH_SIZE]
            output = embed(spec, [chunk.content for chunk in batch])
            vectors.extend({"id": entry.id, "embedding": vector} for entry, vector in zip(batch, output, strict=True))
            if not renew_lease(db, claim):
                return
    except AppError as error:
        active = locked_job(db, claim)
        if active is None:
            return
        job = active[1]
        job.lease_id = None
        if job.attempts >= ATTEMPTS or error.code in {
            "provider_credentials", "local_embeddings_unavailable", "provider_invalid_vectors", "provider_request_failed",
        }:
            job.error_message = error.message
        else:
            job.available_at = datetime.now(UTC) + timedelta(seconds=5 * 2 ** job.attempts)
        record(db, claim.owner_id, "index_document", spec.provider, started, error.code)
        logger.warning("PDF indexing failed for %s (%s).", claim.document_id, error.code)
        return
    active = locked_job(db, claim)
    if active is None:
        return
    document, job = active
    if vectors:
        db.execute(update(DocumentChunk), vectors)
        document.embedding_key = spec.key
        db.delete(job)
    else:
        job.lease_id = None
        job.error_message = "This document has no extracted text to index."
    record(db, claim.owner_id, "index_document", spec.provider, started,
           error_code=None if vectors else "missing_chunks")
