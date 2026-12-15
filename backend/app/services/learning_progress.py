import hashlib
import unicodedata
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.learning import LearningProgress, Subject, Topic


def conflict_insert(db: Session, model):
    driver = db.get_bind().dialect.name
    return sqlite_insert(model) if driver == "sqlite" else postgres_insert(model)


def name_key(value: str | None) -> str:
    normalized = None if value is None else " ".join(unicodedata.normalize("NFKC", value).casefold().split())
    return hashlib.sha256(("\x00" if normalized is None else "\x01" + normalized).encode()).hexdigest()


def resolve_topic(db: Session, owner_id: UUID, subject: str, topic: str | None) -> UUID:
    subject_key = name_key(subject)
    db.execute(conflict_insert(db, Subject).values(
        id=uuid4(), owner_id=owner_id, name=" ".join(subject.split()), name_key=subject_key,
    ).on_conflict_do_nothing(index_elements=[Subject.owner_id, Subject.name_key]))
    subject_id = db.scalars(select(Subject.id).where(
        Subject.owner_id == owner_id, Subject.name_key == subject_key,
    )).one()
    topic_key = name_key(topic)
    db.execute(conflict_insert(db, Topic).values(id=uuid4(), subject_id=subject_id, name_key=topic_key,
                                                name=" ".join(topic.split()) if topic else "General practice")
               .on_conflict_do_nothing(index_elements=[Topic.subject_id, Topic.name_key]))
    return db.scalars(select(Topic.id).where(Topic.subject_id == subject_id, Topic.name_key == topic_key)).one()


def record_attempt(db: Session, topic_id: UUID, total: int, answered: int, correct: int, submitted_at: datetime) -> None:
    progress = LearningProgress
    statement = conflict_insert(db, progress).values(
        topic_id=topic_id, attempt_count=1, question_count=total, answered_count=answered,
        correct_count=correct, last_practiced_at=submitted_at,
    )
    db.execute(statement.on_conflict_do_update(index_elements=[progress.topic_id], set_={
        "attempt_count": progress.attempt_count + 1,
        "question_count": progress.question_count + statement.excluded.question_count,
        "answered_count": progress.answered_count + statement.excluded.answered_count,
        "correct_count": progress.correct_count + statement.excluded.correct_count,
        "last_practiced_at": case((progress.last_practiced_at < statement.excluded.last_practiced_at,
                                  statement.excluded.last_practiced_at), else_=progress.last_practiced_at),
    }))
