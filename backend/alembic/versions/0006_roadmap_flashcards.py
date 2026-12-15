"""Add study roadmaps, flashcard decks, and review history."""

import sqlalchemy as sa
from alembic import op

revision = "0006_roadmap_flashcards"
down_revision = "0005_learning"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "study_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goal", sa.String(240), nullable=False), sa.Column("subject", sa.String(80), nullable=False),
        sa.Column("daily_minutes", sa.Integer(), nullable=False), sa.Column("weekdays", sa.JSON(), nullable=False),
        sa.Column("timezone", sa.String(80), nullable=False), sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("daily_minutes BETWEEN 15 AND 180 AND target_date >= start_date", name="ck_study_plans_schedule"),
    )
    op.create_index("ix_study_plans_owner_updated", "study_plans", ["owner_id", "updated_at", "id"])
    op.create_table(
        "study_tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("plan_id", sa.Uuid(), sa.ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="SET NULL")),
        sa.Column("quiz_id", sa.Uuid(), sa.ForeignKey("quizzes.id", ondelete="SET NULL")),
        sa.Column("position", sa.Integer(), nullable=False), sa.Column("title", sa.String(160), nullable=False),
        sa.Column("topic_label", sa.String(120)), sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False), sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("priority", sa.String(8), nullable=False), sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("duration_minutes BETWEEN 5 AND 180", name="ck_study_tasks_duration"),
        sa.CheckConstraint("priority IN ('normal', 'high')", name="ck_study_tasks_priority"),
        sa.CheckConstraint("kind IN ('review', 'practice', 'flashcards', 'custom')", name="ck_study_tasks_kind"),
        sa.UniqueConstraint("plan_id", "position", name="uq_study_tasks_plan_position"),
    )
    op.create_index("ix_study_tasks_plan_date", "study_tasks", ["plan_id", "due_date"])
    op.create_table(
        "flashcard_decks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="SET NULL")),
        sa.Column("source_filename", sa.String(240), nullable=False), sa.Column("title", sa.String(100), nullable=False),
        sa.Column("topic", sa.String(120)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_flashcard_decks_owner_created", "flashcard_decks", ["owner_id", "created_at", "id"])
    op.create_table(
        "flashcards",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("deck_id", sa.Uuid(), sa.ForeignKey("flashcard_decks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False), sa.Column("front", sa.Text(), nullable=False),
        sa.Column("back", sa.Text(), nullable=False), sa.Column("source_page", sa.Integer(), nullable=False),
        sa.Column("favorite", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("ease", sa.Integer(), server_default="250", nullable=False),
        sa.Column("repetitions", sa.Integer(), server_default="0", nullable=False),
        sa.Column("interval_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("deck_id", "position", name="uq_flashcards_deck_position"),
        sa.CheckConstraint("position >= 1 AND source_page >= 1 AND ease >= 130 AND repetitions >= 0 AND interval_days >= 0",
                           name="ck_flashcards_schedule"),
    )
    op.create_index("ix_flashcards_deck_due", "flashcards", ["deck_id", "due_at"])
    op.create_table(
        "flashcard_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("flashcard_id", sa.Uuid(), sa.ForeignKey("flashcards.id", ondelete="CASCADE"), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False), sa.Column("rating", sa.String(12), nullable=False),
        sa.Column("interval_days", sa.Integer(), nullable=False), sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("flashcard_id", "submission_id", name="uq_flashcard_reviews_submission"),
        sa.CheckConstraint("rating IN ('easy', 'medium', 'difficult')", name="ck_flashcard_reviews_rating"),
    )
    op.create_index("ix_flashcard_reviews_card_date", "flashcard_reviews", ["flashcard_id", "reviewed_at", "id"])


def downgrade() -> None:
    for name in ("flashcard_reviews", "flashcards", "flashcard_decks", "study_tasks", "study_plans"):
        op.drop_table(name)
