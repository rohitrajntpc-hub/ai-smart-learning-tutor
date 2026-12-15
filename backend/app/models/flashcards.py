from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, String, Text, UniqueConstraint, Uuid, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.auth import Base


class FlashcardDeck(Base):
    __tablename__ = "flashcard_decks"
    __table_args__ = (Index("ix_flashcard_decks_owner_created", "owner_id", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    document_id: Mapped[UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    source_filename: Mapped[str] = mapped_column(String(240))
    title: Mapped[str] = mapped_column(String(100))
    topic: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Flashcard(Base):
    __tablename__ = "flashcards"
    __table_args__ = (
        UniqueConstraint("deck_id", "position", name="uq_flashcards_deck_position"),
        CheckConstraint("position >= 1 AND source_page >= 1 AND ease >= 130 AND repetitions >= 0 AND interval_days >= 0",
                        name="ck_flashcards_schedule"),
        Index("ix_flashcards_deck_due", "deck_id", "due_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    deck_id: Mapped[UUID] = mapped_column(ForeignKey("flashcard_decks.id", ondelete="CASCADE"))
    position: Mapped[int]
    front: Mapped[str] = mapped_column(Text)
    back: Mapped[str] = mapped_column(Text)
    source_page: Mapped[int]
    start_seconds: Mapped[float | None] = mapped_column(Float)
    end_seconds: Mapped[float | None] = mapped_column(Float)
    favorite: Mapped[bool] = mapped_column(server_default=false())
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ease: Mapped[int] = mapped_column(server_default="250")
    repetitions: Mapped[int] = mapped_column(server_default="0")
    interval_days: Mapped[int] = mapped_column(server_default="0")
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FlashcardReview(Base):
    __tablename__ = "flashcard_reviews"
    __table_args__ = (
        UniqueConstraint("flashcard_id", "submission_id", name="uq_flashcard_reviews_submission"),
        CheckConstraint("rating IN ('easy', 'medium', 'difficult')", name="ck_flashcard_reviews_rating"),
        Index("ix_flashcard_reviews_card_date", "flashcard_id", "reviewed_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    flashcard_id: Mapped[UUID] = mapped_column(ForeignKey("flashcards.id", ondelete="CASCADE"))
    submission_id: Mapped[UUID] = mapped_column(Uuid)
    rating: Mapped[str] = mapped_column(String(12))
    interval_days: Mapped[int]
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
