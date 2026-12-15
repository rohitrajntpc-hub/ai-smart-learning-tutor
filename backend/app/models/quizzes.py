from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.auth import Base


class Quiz(Base):
    __tablename__ = "quizzes"
    __table_args__ = (
        CheckConstraint("question_type IN ('mcq', 'true_false', 'short_answer')", name="ck_quizzes_question_type"),
        CheckConstraint("difficulty IN ('beginner', 'intermediate', 'advanced')", name="ck_quizzes_difficulty"),
        CheckConstraint("language IN ('en', 'hi')", name="ck_quizzes_language"),
        CheckConstraint("question_count BETWEEN 1 AND 15", name="ck_quizzes_question_count"),
        Index("ix_quizzes_owner_created", "owner_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    document_id: Mapped[UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    topic_id: Mapped[UUID | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL", name="fk_quizzes_topic_id"), index=True)
    source_filename: Mapped[str] = mapped_column(String(240))
    subject: Mapped[str] = mapped_column(String(80))
    topic: Mapped[str | None] = mapped_column(String(120))
    difficulty: Mapped[str] = mapped_column(String(16))
    question_type: Mapped[str] = mapped_column(String(16))
    language: Mapped[str] = mapped_column(String(2))
    question_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"
    __table_args__ = (
        UniqueConstraint("quiz_id", "position", name="uq_quiz_questions_position"),
        CheckConstraint("position >= 1 AND source_page >= 1", name="ck_quiz_questions_position_page"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    quiz_id: Mapped[UUID] = mapped_column(ForeignKey("quizzes.id", ondelete="CASCADE"))
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    options: Mapped[list[dict[str, str]]] = mapped_column(JSON)
    correct_answer: Mapped[str] = mapped_column(Text)
    accepted_answers: Mapped[list[str]] = mapped_column(JSON)
    rubric: Mapped[str | None] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text)
    source_page: Mapped[int]
    start_seconds: Mapped[float | None] = mapped_column(Float)
    end_seconds: Mapped[float | None] = mapped_column(Float)


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (
        UniqueConstraint("quiz_id", "submission_id", name="uq_quiz_attempts_submission"),
        CheckConstraint("total_questions >= 1 AND correct_count BETWEEN 0 AND total_questions",
                        name="ck_quiz_attempts_score"),
        Index("ix_quiz_attempts_recent", "quiz_id", "submitted_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    quiz_id: Mapped[UUID] = mapped_column(ForeignKey("quizzes.id", ondelete="CASCADE"))
    submission_id: Mapped[UUID] = mapped_column(Uuid)
    answer_digest: Mapped[str] = mapped_column(String(64))
    correct_count: Mapped[int]
    total_questions: Mapped[int]
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuizAnswer(Base):
    __tablename__ = "quiz_answers"

    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("quiz_attempts.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[UUID] = mapped_column(ForeignKey("quiz_questions.id", ondelete="CASCADE"), primary_key=True)
    submitted_answer: Mapped[str | None] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean)
    feedback: Mapped[str | None] = mapped_column(Text)
