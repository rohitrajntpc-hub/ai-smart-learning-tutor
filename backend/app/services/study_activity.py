from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.chat import ChatMessage, ChatSession
from app.models.flashcards import Flashcard, FlashcardDeck, FlashcardReview
from app.models.learning import StudyActivity
from app.models.quizzes import Quiz, QuizAttempt
from app.models.roadmap import StudyPlan, StudyTask
from app.schemas.analytics import ActivityReport
from app.schemas.roadmap import UpcomingTask
from app.services.learning_progress import conflict_insert

WINDOW_SECONDS = 30
MAX_DELAY_SECONDS = 20 * 60


def utc_now() -> datetime:
    return datetime.now(UTC)


def aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def get_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise AppError(422, "invalid_timezone", "Choose a valid time zone, such as UTC or Asia/Kolkata.") from error


def window_start(day: date, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=zone).astimezone(UTC)


def report(db: Session, owner_id: UUID, body: ActivityReport, now: datetime) -> int:
    current = int(now.timestamp())
    windows: dict[int, int] = {}
    for item in body.windows:
        if item.start % WINDOW_SECONDS:
            raise AppError(422, "invalid_study_window", "The study activity time window is invalid.")
        elapsed = current - item.start
        if 0 < elapsed <= MAX_DELAY_SECONDS:
            seconds = min(item.active_seconds, elapsed)
            windows[item.start] = max(seconds, windows.get(item.start, 0))
    if not windows:
        return 0
    inserted = conflict_insert(db, StudyActivity).values([
        {"user_id": owner_id, "window_start": datetime.fromtimestamp(start, UTC), "active_seconds": seconds}
        for start, seconds in sorted(windows.items())
    ])
    db.execute(inserted.on_conflict_do_update(
        index_elements=[StudyActivity.user_id, StudyActivity.window_start],
        set_={"active_seconds": inserted.excluded.active_seconds},
        where=inserted.excluded.active_seconds > StudyActivity.active_seconds,
    ))
    db.commit()
    return len(windows)


def activity_days(db: Session, owner_id: UUID, first: date, last: date, zone: ZoneInfo) -> set[date]:
    begin, end = window_start(first, zone), window_start(last + timedelta(days=1), zone)
    study = select(StudyActivity.window_start).where(
        StudyActivity.user_id == owner_id, StudyActivity.window_start >= begin, StudyActivity.window_start < end,
    )
    quizzes = select(QuizAttempt.submitted_at).join(Quiz, QuizAttempt.quiz_id == Quiz.id).where(
        Quiz.owner_id == owner_id, QuizAttempt.submitted_at >= begin, QuizAttempt.submitted_at < end,
    )
    questions = select(ChatMessage.created_at).join(ChatSession, ChatMessage.session_id == ChatSession.id).where(
        ChatSession.owner_id == owner_id, ChatMessage.role == "user",
        ChatMessage.created_at >= begin, ChatMessage.created_at < end,
    )
    tasks = select(StudyTask.completed_at).join(StudyPlan, StudyTask.plan_id == StudyPlan.id).where(
        StudyPlan.owner_id == owner_id, StudyTask.completed_at >= begin, StudyTask.completed_at < end,
    )
    reviews = select(FlashcardReview.reviewed_at).join(Flashcard, FlashcardReview.flashcard_id == Flashcard.id).join(
        FlashcardDeck, Flashcard.deck_id == FlashcardDeck.id,
    ).where(FlashcardDeck.owner_id == owner_id, FlashcardReview.reviewed_at >= begin, FlashcardReview.reviewed_at < end)
    return {aware(timestamp).astimezone(zone).date() for timestamp in db.scalars(study.union_all(quizzes, questions, tasks, reviews))}


def streak_days(db: Session, owner_id: UUID, today: date, zone: ZoneInfo) -> int:
    streak = 0
    end = today
    first_batch = True
    while True:
        begin = end - timedelta(days=31)
        active = activity_days(db, owner_id, begin, end, zone)
        cursor = today - timedelta(days=1) if first_batch and today not in active else end
        first_batch = False
        while cursor >= begin and cursor in active:
            streak += 1
            cursor -= timedelta(days=1)
        if cursor >= begin:
            return streak
        end = cursor


def upcoming_tasks(db: Session, owner_id: UUID, today: date) -> list[UpcomingTask]:
    rows = db.scalars(select(StudyTask).join(StudyPlan, StudyTask.plan_id == StudyPlan.id).where(
        StudyPlan.owner_id == owner_id, StudyTask.completed_at.is_(None), StudyTask.due_date >= today,
    ).order_by(StudyTask.due_date, StudyPlan.updated_at.desc(), StudyTask.position).limit(4))
    return [UpcomingTask(id=task.id, plan_id=task.plan_id, title=task.title,
                         due_date=task.due_date, duration_minutes=task.duration_minutes) for task in rows]
