"""Persist optional tutor follow-up suggestions."""
import sqlalchemy as sa
from alembic import op

revision = "0011_tutor_followups"
down_revision = "0010_pdf_ocr"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("chat_messages", sa.Column("follow_ups", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("chat_messages", "follow_ups")
