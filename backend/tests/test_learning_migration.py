from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event


def test_existing_quiz_attempts_survive_the_learning_migration(tmp_path):
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / "alembic.ini"))
    engine = create_engine(f"sqlite:///{(tmp_path / 'legacy.sqlite').as_posix()}")

    @event.listens_for(engine, "connect")
    def enforce_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    try:
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0004_quizzes")
            owner, quiz, question, attempt, submission = (uuid4().hex for _ in range(5))
            connection.exec_driver_sql("INSERT INTO users(id,email,password_hash) VALUES(?,?,?)",
                                       (owner, "legacy@example.com", "fixture"))
            connection.exec_driver_sql(
                """INSERT INTO quizzes(id,owner_id,source_filename,subject,topic,difficulty,question_type,language,question_count)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (quiz, owner, "Study.pdf", "Biology", "Osmosis", "beginner", "mcq", "en", 1),
            )
            connection.exec_driver_sql(
                """INSERT INTO quiz_questions(id,quiz_id,position,text,options,correct_answer,accepted_answers,explanation,source_page)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (question, quiz, 1, "What moves?", "[]", "A", "[]", "Water moves.", 1),
            )
            connection.exec_driver_sql(
                """INSERT INTO quiz_attempts(id,quiz_id,submission_id,answer_digest,correct_count,total_questions)
                   VALUES(?,?,?,?,?,?)""",
                (attempt, quiz, submission, "fixture", 1, 1),
            )
            connection.exec_driver_sql(
                "INSERT INTO quiz_answers(attempt_id,question_id,submitted_answer,is_correct) VALUES(?,?,?,?)",
                (attempt, question, "A", 1),
            )
            command.upgrade(config, "head")
            assert connection.exec_driver_sql(
                """SELECT s.name,t.name,p.attempt_count,p.answered_count,p.correct_count
                   FROM learning_progress p JOIN topics t ON p.topic_id=t.id JOIN subjects s ON t.subject_id=s.id"""
            ).one() == ("Biology", "Osmosis", 1, 1, 1)
            assert connection.exec_driver_sql("SELECT COUNT(*) FROM quiz_answers").scalar_one() == 1
            connection.exec_driver_sql("DELETE FROM topics")
            assert connection.exec_driver_sql("SELECT topic_id FROM quizzes").scalar_one() is None
            assert connection.exec_driver_sql("SELECT COUNT(*) FROM quiz_attempts").scalar_one() == 1
    finally:
        engine.dispose()
