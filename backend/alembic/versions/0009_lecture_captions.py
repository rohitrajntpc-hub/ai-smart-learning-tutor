"""Hold uploaded lecture captions until the ingestion worker processes them."""
import sqlalchemy as sa
from alembic import op

revision = "0009_lecture_captions"
down_revision = "0008_admin"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ingestion_jobs", sa.Column("captions_text", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("ingestion_jobs", "captions_text")
