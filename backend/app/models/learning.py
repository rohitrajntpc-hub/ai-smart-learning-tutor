from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.auth import Base


class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = (UniqueConstraint("owner_id", "name_key", name="uq_subjects_owner_name"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    name_key: Mapped[str] = mapped_column(String(64))


class Topic(Base):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("subject_id", "name_key", name="uq_topics_subject_name"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    subject_id: Mapped[UUID] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(64))


class LearningProgress(Base):
    __tablename__ = "learning_progress"
    __table_args__ = (CheckConstraint(
        "attempt_count >= 1 AND question_count >= answered_count AND answered_count >= correct_count AND correct_count >= 0",
        name="ck_learning_progress_counts",
    ),)

    topic_id: Mapped[UUID] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True)
    attempt_count: Mapped[int]
    question_count: Mapped[int]
    answered_count: Mapped[int]
    correct_count: Mapped[int]
    last_practiced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StudyActivity(Base):
    __tablename__ = "study_activity"
    __table_args__ = (CheckConstraint("active_seconds BETWEEN 1 AND 30", name="ck_study_activity_seconds"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    active_seconds: Mapped[int]
