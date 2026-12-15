"""Add timestamps to video sources and saved citations."""
import sqlalchemy as sa
from alembic import op

revision = "0007_video_sources"
down_revision = "0006_roadmap_flashcards"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("youtube_id", sa.String(11)))
    for table in ("document_chunks", "quiz_questions", "flashcards"):
        op.add_column(table, sa.Column("start_seconds", sa.Float()))
        op.add_column(table, sa.Column("end_seconds", sa.Float()))


def downgrade():
    for table in ("document_chunks", "quiz_questions", "flashcards"):
        op.drop_column(table, "end_seconds")
        op.drop_column(table, "start_seconds")
    op.drop_column("documents", "youtube_id")
