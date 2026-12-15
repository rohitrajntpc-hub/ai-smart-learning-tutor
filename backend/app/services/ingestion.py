import json
import logging
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import ROOT, settings
from app.models.documents import Document, DocumentChunk, IngestionJob
from app.services.documents import source_path
from app.services.file_store import local_source, remove_source

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
LEASE_SECONDS = 120


@dataclass(frozen=True)
class Claim:
    document_id: UUID
    lease_id: UUID
    deleting: bool
    source_type: str = "pdf"
    youtube_id: str | None = None
    captions_text: str | None = None


def claim_next(db: Session) -> Claim | None:
    now = datetime.now(UTC)
    document = db.scalar(
        select(Document).join(IngestionJob)
        .where(IngestionJob.available_at <= now)
        .order_by(IngestionJob.available_at, Document.id).limit(1)
        .with_for_update(of=Document, skip_locked=True)
    )
    if document is None:
        return None
    job = db.scalar(select(IngestionJob).where(
        IngestionJob.document_id == document.id, IngestionJob.available_at <= now,
    ))
    if job is None:
        return None
    deleting = document.status == "deleting"
    if not deleting and job.attempts >= MAX_ATTEMPTS:
        document.status = "failed"
        document.error_message = "Processing stopped after several tries. Upload the source again to retry."
        db.delete(job)
        db.commit()
        return None
    lease = uuid4()
    job.lease_id = lease
    job.attempts += 1
    job.available_at = now + timedelta(seconds=LEASE_SECONDS if document.source_type == "pdf" else 680)
    if not deleting:
        document.status = "processing"
    result = Claim(document.id, lease, deleting, document.source_type, document.youtube_id,
                   None if deleting else job.captions_text)
    db.commit()
    return result


def current_job(db: Session, claim: Claim) -> tuple[Document, IngestionJob] | None:
    document = db.scalar(select(Document).where(Document.id == claim.document_id).with_for_update())
    if document is None:
        return None
    job = db.get(IngestionJob, document.id)
    if job is None or job.lease_id != claim.lease_id:
        return None
    return document, job


def finish(db: Session, claim: Claim, result: dict) -> None:
    record = current_job(db, claim)
    if record is None:
        return
    document, job = record
    if "invalid" in result:
        document.status = "failed"
        document.error_message = result["invalid"]
    else:
        for page, position, text, *times in result["chunks"]:
            start, end = times if times else (None, None)
            db.add(DocumentChunk(document_id=document.id, page_number=page, position=position, content=text,
                                 start_seconds=start, end_seconds=end))
        document.page_count = result["page_count"]
        document.ocr_pages = result.get("ocr_pages")
        document.pages_without_text = result.get("pages_without_text")
        document.error_message = None
        document.status = "ready"
    db.delete(job)
    db.commit()


def retry(db: Session, claim: Claim) -> None:
    record = current_job(db, claim)
    if record is None:
        return
    document, job = record
    if not claim.deleting and job.attempts >= MAX_ATTEMPTS:
        document.status = "failed"
        document.error_message = "The source could not be processed after several tries. Try uploading it again."
        db.delete(job)
    else:
        if not claim.deleting:
            document.status = "queued"
        job.lease_id = None
        job.available_at = datetime.now(UTC) + timedelta(seconds=min(60, 2 ** min(job.attempts, 6)))
    db.commit()


def process_claim(db: Session, claim: Claim) -> None:
    file = source_path(claim.document_id, claim.source_type)
    if claim.deleting:
        record = current_job(db, claim)
        if record is None:
            return
        try:
            remove_source(file)
        except OSError:
            db.rollback()
            retry(db, claim)
        else:
            db.delete(record[0])
            db.commit()
        return
    try:
        pdf = claim.source_type == "pdf"
        module = "app.services.pdf_extract" if pdf else "app.services.video_extract"
        extra = [] if pdf else [claim.source_type, claim.youtube_id or ""]
        if claim.captions_text is not None:
            extra.append("--captions-stdin")
        with local_source(file, optional=claim.source_type == "youtube") as materialized:
            completed = subprocess.run(
                [sys.executable, "-m", module, str(materialized), *extra],
                cwd=ROOT / "backend", check=True, capture_output=True, encoding="utf-8", input=claim.captions_text,
                timeout=settings.pdf_timeout_seconds if pdf else 620,
            )
        result = json.loads(completed.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        logger.warning("Source extraction attempt failed for %s (%s).", claim.document_id, type(error).__name__)
        retry(db, claim)
    else:
        finish(db, claim, result)
