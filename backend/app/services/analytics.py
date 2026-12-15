from collections import defaultdict
from datetime import date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Float, cast, distinct, func, select
from sqlalchemy.orm import Session

from app.models.chat import ChatMessage, ChatSession
from app.models.documents import Document
from app.models.flashcards import Flashcard, FlashcardDeck
from app.models.learning import LearningProgress, StudyActivity, Subject, Topic
from app.models.quizzes import Quiz, QuizAnswer, QuizAttempt
from app.schemas.analytics import (
    ActivityEvent, DailyPerformance, Dashboard, DashboardMetrics, PerformanceView,
    Recommendation, SubjectProgress, SubjectsView, TopicList, TopicProgress,
)
from app.services.study_activity import aware, streak_days, upcoming_tasks, window_start

MIN_ANSWERS = 4
MIN_ATTEMPTS = 2
WEAK_THRESHOLD = 70
STRONG_THRESHOLD = 85


def percentage(correct: int, total: int) -> float | None:
    return 100 * correct / total if total else None


def round_score(value: float | None) -> float | None:
    return round(value, 1) if value is not None else None


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def score_expression():
    return 100.0 * cast(QuizAttempt.correct_count, Float) / QuizAttempt.total_questions


def topic_history(db: Session, owner_id: UUID) -> dict[UUID, list[tuple[int, int]]]:
    rank = func.row_number().over(
        partition_by=Quiz.topic_id, order_by=(QuizAttempt.submitted_at.desc(), QuizAttempt.id.desc()),
    ).label("rank")
    ranked = select(Quiz.topic_id, QuizAttempt.id, QuizAttempt.correct_count, rank).join(
        QuizAttempt, QuizAttempt.quiz_id == Quiz.id,
    ).where(Quiz.owner_id == owner_id, Quiz.topic_id.is_not(None)).subquery()
    rows = db.execute(select(
        ranked.c.topic_id, ranked.c.correct_count, func.count(QuizAnswer.submitted_answer),
    ).outerjoin(QuizAnswer, QuizAnswer.attempt_id == ranked.c.id).where(ranked.c.rank <= 4)
        .group_by(ranked.c.topic_id, ranked.c.id, ranked.c.correct_count, ranked.c.rank)
        .order_by(ranked.c.topic_id, ranked.c.rank)).all()
    history: dict[UUID, list[tuple[int, int]]] = defaultdict(list)
    for topic_id, correct, answered in rows:
        history[topic_id].append((correct, answered))
    return history


def build_topic_progress(topic: Topic, subject: Subject, progress: LearningProgress,
                         history: list[tuple[int, int]]) -> TopicProgress:
    accuracy = percentage(progress.correct_count, progress.answered_count)
    recent = history[:2]
    former = history[2:]
    recent_answered = sum(ans for _, ans in recent)
    recent_accuracy = percentage(sum(correct for correct, _ in recent), recent_answered)
    former_accuracy = percentage(sum(correct for correct, _ in former), sum(ans for _, ans in former))
    change = recent_accuracy - former_accuracy if recent_accuracy is not None and former_accuracy is not None else None
    use_recent = len(recent) == 2 and recent_answered >= MIN_ANSWERS and recent_accuracy is not None
    evidence = recent_accuracy if use_recent else accuracy
    confidence = "low"
    status = "insufficient"
    if progress.attempt_count >= MIN_ATTEMPTS and progress.answered_count >= MIN_ANSWERS and accuracy is not None:
        confidence = "high" if progress.attempt_count >= 4 and progress.answered_count >= 12 else "moderate"
        status = "weak" if evidence < WEAK_THRESHOLD else "strong" if evidence >= STRONG_THRESHOLD else "developing"
    return TopicProgress(
        id=topic.id, subject=subject.name, topic=topic.name, attempt_count=progress.attempt_count,
        question_count=progress.question_count, answered_count=progress.answered_count,
        correct_count=progress.correct_count, incorrect_count=progress.answered_count - progress.correct_count,
        accuracy=round_score(accuracy), recent_accuracy=round_score(recent_accuracy), change=round_score(change),
        evidence_accuracy=round_score(evidence), evidence_answered_count=recent_answered if use_recent else progress.answered_count,
        basis="recent" if use_recent else "overall", confidence=confidence, status=status, last_practiced_at=aware(progress.last_practiced_at),
    )


def progress_topics(db: Session, owner_id: UUID) -> list[TopicProgress]:
    rows = db.execute(select(Topic, Subject, LearningProgress).join(Subject, Topic.subject_id == Subject.id)
                      .join(LearningProgress, LearningProgress.topic_id == Topic.id).where(Subject.owner_id == owner_id)
                      .order_by(LearningProgress.last_practiced_at.desc(), Topic.id)).all()
    if not rows:
        return []
    history = topic_history(db, owner_id)
    return [build_topic_progress(topic, subject, progress, history.get(topic.id, []))
            for topic, subject, progress in rows]


def weak_first(items: list[TopicProgress]) -> list[TopicProgress]:
    def order(item: TopicProgress):
        score = item.evidence_accuracy
        return (score if score is not None else 101, -item.incorrect_count, str(item.id))

    return sorted((item for item in items if item.status == "weak"), key=order)


def topics_view(db: Session, owner_id: UUID, page: int, per_page: int, status: str | None = None) -> TopicList:
    items = progress_topics(db, owner_id)
    if status == "weak":
        items = weak_first(items)
    elif status:
        items = [item for item in items if item.status == status]
    start = (page - 1) * per_page
    return TopicList(items=items[start:start + per_page], has_more=len(items) > start + per_page)


def subjects_view(db: Session, owner_id: UUID) -> SubjectsView:
    rows = db.execute(select(
        Subject.id, Subject.name, func.sum(LearningProgress.attempt_count),
        func.sum(LearningProgress.answered_count), func.sum(LearningProgress.correct_count),
        func.count(Topic.id),
    ).join(Topic, Topic.subject_id == Subject.id).join(LearningProgress, LearningProgress.topic_id == Topic.id)
        .where(Subject.owner_id == owner_id).group_by(Subject.id, Subject.name)
        .order_by(func.sum(LearningProgress.attempt_count).desc(), Subject.name).limit(100)).all()
    return SubjectsView(items=[
        SubjectProgress(id=subject_id, subject=name, attempt_count=attempts, answered_count=answered,
                        accuracy=round_score(percentage(correct, answered)), practiced_topics=topics)
        for subject_id, name, attempts, answered, correct, topics in rows
    ])


def performance(db: Session, owner_id: UUID, zone: ZoneInfo, days: int, now: datetime) -> PerformanceView:
    today = now.astimezone(zone).date()
    first = today - timedelta(days=days - 1)
    begin, prior_begin = window_start(first, zone), window_start(first - timedelta(days=days), zone)
    active: dict[date, int] = defaultdict(int)
    for timestamp, seconds in db.execute(select(StudyActivity.window_start, StudyActivity.active_seconds).where(
        StudyActivity.user_id == owner_id, StudyActivity.window_start >= begin, StudyActivity.window_start <= now,
    )):
        active[aware(timestamp).astimezone(zone).date()] += seconds
    by_day: dict[date, list[float]] = defaultdict(list)
    current: list[float] = []
    prior: list[float] = []
    for timestamp, score in db.execute(select(QuizAttempt.submitted_at, score_expression())
        .join(Quiz, QuizAttempt.quiz_id == Quiz.id).where(
            Quiz.owner_id == owner_id, QuizAttempt.submitted_at >= prior_begin, QuizAttempt.submitted_at <= now,
        )):
        day = aware(timestamp).astimezone(zone).date()
        if day < first:
            prior.append(score)
        else:
            current.append(score)
            by_day[day].append(score)
    points = [DailyPerformance(day=day, active_seconds=active.get(day, 0), attempts=len(by_day.get(day, [])),
                               average_score=round_score(mean(by_day.get(day, []))))
              for offset in range(days) for day in [first + timedelta(days=offset)]]
    recent_avg, prior_avg = mean(current), mean(prior)
    return PerformanceView(
        days=days, timezone=zone.key, points=points, active_seconds=sum(active.values()), attempt_count=len(current),
        average_score=round_score(recent_avg), comparison_score=round_score(prior_avg),
        change=round_score(recent_avg - prior_avg if recent_avg is not None and prior_avg is not None else None),
    )


def recent_activity(db: Session, owner_id: UUID) -> list[ActivityEvent]:
    quiz_rows = db.execute(select(Quiz.id, Quiz.subject, Quiz.topic, QuizAttempt.id, QuizAttempt.submitted_at,
                                 score_expression()).join(QuizAttempt, QuizAttempt.quiz_id == Quiz.id)
                           .where(Quiz.owner_id == owner_id).order_by(QuizAttempt.submitted_at.desc(), QuizAttempt.id)
                           .limit(6)).all()
    document_rows = db.execute(select(Document.id, Document.filename, Document.created_at, Document.source_type).where(
        Document.owner_id == owner_id, Document.status != "deleting",
    ).order_by(Document.created_at.desc(), Document.id).limit(6)).all()
    chat_rows = db.execute(select(ChatSession.id, ChatSession.title, func.max(ChatMessage.created_at).label("last"))
                           .join(ChatMessage, ChatMessage.session_id == ChatSession.id)
                           .where(ChatSession.owner_id == owner_id, ChatMessage.role == "user")
                           .group_by(ChatSession.id, ChatSession.title).order_by(func.max(ChatMessage.created_at).desc(), ChatSession.id)
                           .limit(6)).all()
    events = [ActivityEvent(kind="quiz", id=quiz_id, title=topic or subject, occurred_at=aware(when),
                            attempt_id=attempt_id, score=round_score(score))
              for quiz_id, subject, topic, attempt_id, when, score in quiz_rows]
    events.extend(ActivityEvent(kind="document" if source_type == "pdf" else "video",
                                id=doc_id, title=name, occurred_at=aware(when))
                  for doc_id, name, when, source_type in document_rows)
    events.extend(ActivityEvent(kind="tutor", id=chat_id, title=name, occurred_at=aware(when))
                  for chat_id, name, when in chat_rows)
    return sorted(events, key=lambda item: (item.occurred_at, item.kind, item.id), reverse=True)[:6]


def recommend(db: Session, owner_id: UUID, weak: list[TopicProgress], now: datetime) -> Recommendation:
    if weak:
        topic = weak[0]
        row = db.execute(select(Quiz.id, Quiz.document_id, QuizAttempt.id).join(
            QuizAttempt, QuizAttempt.quiz_id == Quiz.id,
        ).where(Quiz.owner_id == owner_id, Quiz.topic_id == topic.id)
            .order_by(QuizAttempt.submitted_at.desc(), QuizAttempt.id.desc()).limit(1)).one_or_none()
        if row:
            quiz_id, document_id, attempt_id = row
            source_type = db.scalar(select(Document.source_type).where(
                Document.id == document_id, Document.owner_id == owner_id, Document.status == "ready",
            )) if document_id else None
            return Recommendation(kind="review_topic", topic=topic.topic, subject=topic.subject,
                                  quiz_id=quiz_id, attempt_id=attempt_id, document_id=document_id if source_type else None,
                                  source_type=source_type, accuracy=topic.evidence_accuracy,
                                  answered_count=topic.evidence_answered_count)
    due_cards = db.scalar(select(func.count(Flashcard.id))
                          .join(FlashcardDeck, FlashcardDeck.id == Flashcard.deck_id)
                          .where(FlashcardDeck.owner_id == owner_id, Flashcard.due_at <= now))
    if due_cards:
        return Recommendation(kind="review_cards", due_cards=due_cards)
    attempt = db.execute(select(Quiz.id, Quiz.topic, Quiz.subject, QuizAttempt.id)
                         .join(QuizAttempt, QuizAttempt.quiz_id == Quiz.id).where(Quiz.owner_id == owner_id)
                         .order_by(QuizAttempt.submitted_at.desc(), QuizAttempt.id.desc()).limit(1)).one_or_none()
    if attempt:
        quiz_id, topic_name, subject_name, attempt_id = attempt
        return Recommendation(kind="review_attempt", quiz_id=quiz_id, topic=topic_name or subject_name,
                              attempt_id=attempt_id)
    source = db.execute(select(Document.id, Document.source_type)
                        .where(Document.owner_id == owner_id, Document.status == "ready")
                        .order_by(Document.created_at.desc(), Document.id.desc()).limit(1)).one_or_none()
    if not source:
        return Recommendation(kind="add_pdf")
    document_id, source_type = source
    return Recommendation(kind="practice_pdf" if source_type == "pdf" else "practice_video",
                          document_id=document_id, source_type=source_type)


def dashboard(db: Session, owner_id: UUID, zone: ZoneInfo, now: datetime) -> Dashboard:
    today = now.astimezone(zone).date()
    active = db.scalar(select(func.coalesce(func.sum(StudyActivity.active_seconds), 0))
                       .where(StudyActivity.user_id == owner_id))
    documents = db.scalar(select(func.count(Document.id)).where(
        Document.owner_id == owner_id, Document.source_type == "pdf", Document.status != "deleting",
    ))
    quizzes, attempts, average = db.execute(select(
        func.count(distinct(QuizAttempt.quiz_id)), func.count(QuizAttempt.id), func.avg(score_expression()),
    ).join(Quiz, QuizAttempt.quiz_id == Quiz.id).where(Quiz.owner_id == owner_id)).one()
    weak = weak_first(progress_topics(db, owner_id))
    events = recent_activity(db, owner_id)
    return Dashboard(
        date=today, metrics=DashboardMetrics(
            active_seconds=active or 0, documents_uploaded=documents or 0, quizzes_completed=quizzes,
            quiz_attempts=attempts, average_quiz_score=round_score(average), streak_days=streak_days(db, owner_id, today, zone),
        ),
        weak_topics=weak[:4], recent_activity=events, upcoming_tasks=upcoming_tasks(db, owner_id, today), recommendation=recommend(db, owner_id, weak, now),
    )
