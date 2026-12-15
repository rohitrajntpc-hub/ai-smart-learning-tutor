"""Record PDF OCR coverage."""
import sqlalchemy as sa
from alembic import op

revision = "0010_pdf_ocr"
down_revision = "0009_lecture_captions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("ocr_pages", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("pages_without_text", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("documents", "pages_without_text")
    op.drop_column("documents", "ocr_pages")
