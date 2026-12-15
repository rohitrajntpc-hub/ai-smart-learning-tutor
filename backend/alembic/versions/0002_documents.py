"""Add document ownership, extracted chunks, and ingestion jobs."""

import sqlalchemy as sa
from alembic import op

revision = "0002_documents"
down_revision = "0001_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(240), nullable=False),
        sa.Column("source_type", sa.String(16), nullable=False, server_default="pdf"),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("page_count", sa.Integer()),
        sa.Column("error_message", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("source_type IN ('pdf', 'youtube', 'video')", name="ck_documents_source_type"),
        sa.CheckConstraint("status IN ('queued', 'processing', 'ready', 'failed', 'deleting')", name="ck_documents_status"),
    )
    op.create_index("ix_documents_owner_created", "documents", ["owner_id", "created_at", "id"])
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.CheckConstraint("page_number >= 1 AND position >= 0", name="ck_document_chunks_position"),
        sa.UniqueConstraint("document_id", "page_number", "position", name="uq_document_chunks_page_position"),
    )
    op.create_table(
        "ingestion_jobs",
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_id", sa.Uuid()),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_ingestion_jobs_available_at", "ingestion_jobs", ["available_at"])


def downgrade() -> None:
    op.drop_table("ingestion_jobs")
    op.drop_table("document_chunks")
    op.drop_table("documents")
