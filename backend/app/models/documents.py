from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, CheckConstraint, DateTime, Float, ForeignKey, Index, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.auth import Base


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("source_type IN ('pdf', 'youtube', 'video')", name="ck_documents_source_type"),
        CheckConstraint("status IN ('queued', 'processing', 'ready', 'failed', 'deleting')", name="ck_documents_status"),
        Index("ix_documents_owner_created", "owner_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(240))
    source_type: Mapped[str] = mapped_column(String(16), server_default="pdf")
    status: Mapped[str] = mapped_column(String(16), server_default="queued")
    youtube_id: Mapped[str | None] = mapped_column(String(11))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    embedding_key: Mapped[str | None] = mapped_column(String(64))
    page_count: Mapped[int | None]
    ocr_pages: Mapped[int | None]
    pages_without_text: Mapped[int | None]
    error_message: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint("page_number >= 1 AND position >= 0", name="ck_document_chunks_position"),
        UniqueConstraint("document_id", "page_number", "position", name="uq_document_chunks_page_position"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    page_number: Mapped[int]
    position: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    start_seconds: Mapped[float | None] = mapped_column(Float)
    end_seconds: Mapped[float | None] = mapped_column(Float)
    embedding: Mapped[list[float] | None] = mapped_column(Vector())


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (Index("ix_ingestion_jobs_available_at", "available_at"),)

    document_id: Mapped[UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lease_id: Mapped[UUID | None] = mapped_column(Uuid)
    attempts: Mapped[int] = mapped_column(server_default="0")
    captions_text: Mapped[str | None] = mapped_column(Text)
