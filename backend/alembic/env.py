from alembic import context

from app.core.config import settings
from app.db.session import engine
from app.models import admin, chat, documents, flashcards, indexing, learning, quizzes, roadmap  # Register models for autogenerate.
from app.models.auth import Base


def run_migrations() -> None:
    if context.is_offline_mode():
        context.configure(url=settings.db_url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    provided = context.config.attributes.get("connection")
    if provided is not None:
        configure_connection(provided)
        return
    with engine.connect() as connection:
        configure_connection(connection)


def configure_connection(connection) -> None:
    def include_object(obj, name, type_, reflected, compare_to):
        if (connection.dialect.name != "sqlite" or type_ != "foreign_key_constraint"
                or obj.table.name != "quizzes" or tuple(obj.column_keys) != ("topic_id",)):
            return True
        # SQLite reports inline FK actions in the pragma, but SQLAlchemy's DDL
        # reflection only recovers actions from table-level constraints.
        foreign_keys = connection.exec_driver_sql("PRAGMA foreign_key_list(quizzes)").mappings()
        matches_pragma = any(row["from"] == "topic_id" and row["table"] == "topics"
                             and row["to"] == "id" and row["on_delete"] == "SET NULL" for row in foreign_keys)
        return not matches_pragma or (not reflected and obj.ondelete != "SET NULL")

    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True, include_object=include_object)
    with context.begin_transaction():
        context.run_migrations()


run_migrations()
