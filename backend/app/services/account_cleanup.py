from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.admin import StorageDeletion
from app.services.documents import source_path
from app.services.file_store import remove_source


def remove_next(db: Session) -> bool:
    now = datetime.now(UTC)
    job = db.scalar(select(StorageDeletion).where(StorageDeletion.available_at <= now)
                    .order_by(StorageDeletion.available_at).limit(1).with_for_update(skip_locked=True))
    if not job:
        return False
    try:
        remove_source(source_path(job.document_id, job.source_type))
    except OSError:
        job.available_at = now + timedelta(minutes=1)
    else:
        db.delete(job)
    db.commit()
    return True
