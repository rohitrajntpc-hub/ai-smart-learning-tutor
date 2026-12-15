from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, Date, DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.auth import Base


class StudyPlan(Base):
    __tablename__ = "study_plans"
    __table_args__ = (
        CheckConstraint("daily_minutes BETWEEN 15 AND 180 AND target_date >= start_date", name="ck_study_plans_schedule"),
        Index("ix_study_plans_owner_updated", "owner_id", "updated_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    goal: Mapped[str] = mapped_column(String(240))
    subject: Mapped[str] = mapped_column(String(80))
    daily_minutes: Mapped[int]
    weekdays: Mapped[list[int]] = mapped_column(JSON)
    timezone: Mapped[str] = mapped_column(String(80))
    start_date: Mapped[date] = mapped_column(Date)
    target_date: Mapped[date] = mapped_column(Date)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StudyTask(Base):
    __tablename__ = "study_tasks"
    __table_args__ = (
        CheckConstraint("duration_minutes BETWEEN 5 AND 180", name="ck_study_tasks_duration"),
        CheckConstraint("priority IN ('normal', 'high')", name="ck_study_tasks_priority"),
        CheckConstraint("kind IN ('review', 'practice', 'flashcards', 'custom')", name="ck_study_tasks_kind"),
        UniqueConstraint("plan_id", "position", name="uq_study_tasks_plan_position"),
        Index("ix_study_tasks_plan_date", "plan_id", "due_date"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("study_plans.id", ondelete="CASCADE"))
    document_id: Mapped[UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    quiz_id: Mapped[UUID | None] = mapped_column(ForeignKey("quizzes.id", ondelete="SET NULL"))
    position: Mapped[int]
    title: Mapped[str] = mapped_column(String(160))
    topic_label: Mapped[str | None] = mapped_column(String(120))
    due_date: Mapped[date] = mapped_column(Date)
    duration_minutes: Mapped[int]
    kind: Mapped[str] = mapped_column(String(16))
    priority: Mapped[str] = mapped_column(String(8))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
