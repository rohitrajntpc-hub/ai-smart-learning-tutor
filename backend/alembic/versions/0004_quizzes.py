"""Add private quiz questions and scored attempts."""

import sqlalchemy as sa
from alembic import op

revision = "0004_quizzes"
down_revision = "0003_tutor"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "quizzes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="SET NULL")),
        sa.Column("source_filename", sa.String(240), nullable=False),
        sa.Column("subject", sa.String(80), nullable=False),
        sa.Column("topic", sa.String(120)),
        sa.Column("difficulty", sa.String(16), nullable=False),
        sa.Column("question_type", sa.String(16), nullable=False),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("question_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("question_type IN ('mcq', 'true_false', 'short_answer')", name="ck_quizzes_question_type"),
        sa.CheckConstraint("difficulty IN ('beginner', 'intermediate', 'advanced')", name="ck_quizzes_difficulty"),
        sa.CheckConstraint("language IN ('en', 'hi')", name="ck_quizzes_language"),
        sa.CheckConstraint("question_count BETWEEN 1 AND 15", name="ck_quizzes_question_count"),
    )
    op.create_index("ix_quizzes_owner_created", "quizzes", ["owner_id", "created_at", "id"])
    op.create_table(
        "quiz_questions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("quiz_id", sa.Uuid(), sa.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("correct_answer", sa.Text(), nullable=False),
        sa.Column("accepted_answers", sa.JSON(), nullable=False),
        sa.Column("rubric", sa.Text()),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("source_page", sa.Integer(), nullable=False),
        sa.UniqueConstraint("quiz_id", "position", name="uq_quiz_questions_position"),
        sa.CheckConstraint("position >= 1 AND source_page >= 1", name="ck_quiz_questions_position_page"),
    )
    op.create_table(
        "quiz_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("quiz_id", sa.Uuid(), sa.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("answer_digest", sa.String(64), nullable=False),
        sa.Column("correct_count", sa.Integer(), nullable=False),
        sa.Column("total_questions", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("quiz_id", "submission_id", name="uq_quiz_attempts_submission"),
        sa.CheckConstraint("total_questions >= 1 AND correct_count BETWEEN 0 AND total_questions",
                           name="ck_quiz_attempts_score"),
    )
    op.create_index("ix_quiz_attempts_recent", "quiz_attempts", ["quiz_id", "submitted_at", "id"])
    op.create_table(
        "quiz_answers",
        sa.Column("attempt_id", sa.Uuid(), sa.ForeignKey("quiz_attempts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("question_id", sa.Uuid(), sa.ForeignKey("quiz_questions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("submitted_answer", sa.Text()),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("feedback", sa.Text()),
    )


def downgrade() -> None:
    op.drop_table("quiz_answers")
    op.drop_table("quiz_attempts")
    op.drop_table("quiz_questions")
    op.drop_table("quizzes")
