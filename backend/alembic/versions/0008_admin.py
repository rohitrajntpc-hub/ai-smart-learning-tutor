"""Add administrator settings, reports, and account cleanup jobs."""
import sqlalchemy as sa
from alembic import op

revision = "0008_admin"
down_revision = "0007_video_sources"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("disabled_at", sa.DateTime(timezone=True)))
    op.create_table("platform_settings",
                    sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("registration_open", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.create_table("content_reports",
                    sa.Column("id", sa.Uuid(), primary_key=True),
                    sa.Column("message_id", sa.Uuid(), sa.ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False, unique=True),
                    sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("reason", sa.String(500), nullable=False),
                    sa.Column("resolved", sa.Boolean(), server_default=sa.false(), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_content_reports_user_id", "content_reports", ["user_id"])
    op.create_table("storage_deletions",
                    sa.Column("document_id", sa.Uuid(), primary_key=True),
                    sa.Column("source_type", sa.String(16), nullable=False),
                    sa.Column("available_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_storage_deletions_available_at", "storage_deletions", ["available_at"])


def downgrade():
    for table in ("storage_deletions", "content_reports", "platform_settings"):
        op.drop_table(table)
    op.drop_column("users", "disabled_at")
