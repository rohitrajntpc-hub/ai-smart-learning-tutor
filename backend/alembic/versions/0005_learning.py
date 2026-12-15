"""Add subject and topic progress, backfill attempts, and store study time."""

import hashlib
import unicodedata
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0005_learning"
down_revision = "0004_quizzes"
branch_labels = None
depends_on = None


def _name_key(value: str | None) -> str:
    normalized = None if value is None else " ".join(unicodedata.normalize("NFKC", value).casefold().split())
    return hashlib.sha256(("\x00" if normalized is None else "\x01" + normalized).encode()).hexdigest()


def _backfill(connection, subjects, topics, progress) -> None:
    quizzes = sa.table("quizzes", sa.column("id", sa.Uuid()), sa.column("owner_id", sa.Uuid()),
                       sa.column("subject", sa.String()), sa.column("topic", sa.String()),
                       sa.column("topic_id", sa.Uuid()), sa.column("created_at", sa.DateTime()))
    attempts = sa.table("quiz_attempts", sa.column("id", sa.Uuid()), sa.column("quiz_id", sa.Uuid()),
                        sa.column("total_questions", sa.Integer()), sa.column("correct_count", sa.Integer()),
                        sa.column("submitted_at", sa.DateTime(timezone=True)))
    answers = sa.table("quiz_answers", sa.column("attempt_id", sa.Uuid()), sa.column("submitted_answer", sa.Text()))
    subject_ids, topic_ids, quiz_updates = {}, {}, []
    new_subjects, new_topics = [], []
    records = connection.execute(sa.select(quizzes.c.id, quizzes.c.owner_id, quizzes.c.subject, quizzes.c.topic)
                                 .order_by(quizzes.c.created_at, quizzes.c.id))
    for quiz_id, owner_id, subject_name, topic_name in records:
        subject_key = (owner_id, _name_key(subject_name))
        if subject_key not in subject_ids:
            subject_ids[subject_key] = uuid4()
            new_subjects.append({"id": subject_ids[subject_key], "owner_id": owner_id,
                                 "name": " ".join(subject_name.split()), "name_key": subject_key[1]})
        subject_id = subject_ids[subject_key]
        topic_key = (subject_id, _name_key(topic_name))
        if topic_key not in topic_ids:
            topic_ids[topic_key] = uuid4()
            new_topics.append({"id": topic_ids[topic_key], "subject_id": subject_id,
                               "name": " ".join(topic_name.split()) if topic_name else "General practice",
                               "name_key": topic_key[1]})
        quiz_updates.append({"quiz_key": quiz_id, "topic_key": topic_ids[topic_key]})
    if not quiz_updates:
        return
    connection.execute(subjects.insert(), new_subjects)
    connection.execute(topics.insert(), new_topics)
    connection.execute(quizzes.update().where(quizzes.c.id == sa.bindparam("quiz_key", type_=sa.Uuid()))
                       .values(topic_id=sa.bindparam("topic_key", type_=sa.Uuid())), quiz_updates)
    answered = sa.select(answers.c.attempt_id,
                         sa.func.count(answers.c.submitted_answer).label("count")).group_by(answers.c.attempt_id).subquery()
    totals = sa.select(
        quizzes.c.topic_id, sa.func.count(attempts.c.id), sa.func.sum(attempts.c.total_questions),
        sa.func.sum(sa.func.coalesce(answered.c.count, 0)), sa.func.sum(attempts.c.correct_count),
        sa.func.max(attempts.c.submitted_at),
    ).select_from(quizzes.join(attempts, quizzes.c.id == attempts.c.quiz_id)
                  .outerjoin(answered, answered.c.attempt_id == attempts.c.id)).group_by(quizzes.c.topic_id)
    connection.execute(progress.insert().from_select(
        ["topic_id", "attempt_count", "question_count", "answered_count", "correct_count", "last_practiced_at"], totals,
    ))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("The learning migration backfills existing quizzes. Run alembic upgrade head with a database connection.")
    subjects = op.create_table(
        "subjects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("name_key", sa.String(64), nullable=False),
        sa.UniqueConstraint("owner_id", "name_key", name="uq_subjects_owner_name"),
    )
    topics = op.create_table(
        "topics",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("subject_id", sa.Uuid(), sa.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("name_key", sa.String(64), nullable=False),
        sa.UniqueConstraint("subject_id", "name_key", name="uq_topics_subject_name"),
    )
    progress = op.create_table(
        "learning_progress",
        sa.Column("topic_id", sa.Uuid(), sa.ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("question_count", sa.Integer(), nullable=False),
        sa.Column("answered_count", sa.Integer(), nullable=False),
        sa.Column("correct_count", sa.Integer(), nullable=False),
        sa.Column("last_practiced_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "attempt_count >= 1 AND question_count >= answered_count AND answered_count >= correct_count AND correct_count >= 0",
            name="ck_learning_progress_counts",
        ),
    )
    op.create_table(
        "study_activity",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("window_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("active_seconds", sa.Integer(), nullable=False),
        sa.CheckConstraint("active_seconds BETWEEN 1 AND 30", name="ck_study_activity_seconds"),
    )
    connection = op.get_bind()
    if connection.dialect.name == "sqlite":
        op.execute("ALTER TABLE quizzes ADD COLUMN topic_id CHAR(32) REFERENCES topics(id) ON DELETE SET NULL")
    else:
        op.add_column("quizzes", sa.Column("topic_id", sa.Uuid(), sa.ForeignKey(
            "topics.id", ondelete="SET NULL", name="fk_quizzes_topic_id",
        )))
    op.create_index("ix_quizzes_topic_id", "quizzes", ["topic_id"])
    _backfill(connection, subjects, topics, progress)


def downgrade() -> None:
    op.drop_index("ix_quizzes_topic_id", table_name="quizzes")
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("fk_quizzes_topic_id", "quizzes", type_="foreignkey")
    op.drop_column("quizzes", "topic_id")
    op.drop_table("study_activity")
    op.drop_table("learning_progress")
    op.drop_table("topics")
    op.drop_table("subjects")
