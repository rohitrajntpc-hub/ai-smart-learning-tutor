from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt

from app.schemas.roadmap import UpcomingTask

PositiveSeconds = Annotated[StrictInt, Field(ge=1, le=30)]


class ActivityWindow(BaseModel):
    start: Annotated[StrictInt, Field(ge=0, le=4_102_444_800)]
    active_seconds: PositiveSeconds


class ActivityReport(BaseModel):
    windows: list[ActivityWindow] = Field(min_length=1, max_length=40)


class ActivityRecorded(BaseModel):
    accepted: int


class TopicProgress(BaseModel):
    id: UUID
    subject: str
    topic: str
    attempt_count: int
    question_count: int
    answered_count: int
    correct_count: int
    incorrect_count: int
    accuracy: float | None
    recent_accuracy: float | None
    change: float | None
    evidence_accuracy: float | None
    evidence_answered_count: int
    basis: Literal["overall", "recent"]
    confidence: Literal["low", "moderate", "high"]
    status: Literal["insufficient", "weak", "developing", "strong"]
    last_practiced_at: datetime


class TopicList(BaseModel):
    items: list[TopicProgress]
    has_more: bool


class SubjectProgress(BaseModel):
    id: UUID
    subject: str
    attempt_count: int
    answered_count: int
    accuracy: float | None
    practiced_topics: int


class SubjectsView(BaseModel):
    items: list[SubjectProgress]


class DailyPerformance(BaseModel):
    day: date
    active_seconds: int = 0
    attempts: int = 0
    average_score: float | None = None


class PerformanceView(BaseModel):
    days: int
    timezone: str
    points: list[DailyPerformance]
    active_seconds: int
    attempt_count: int
    average_score: float | None
    comparison_score: float | None
    change: float | None


class DashboardMetrics(BaseModel):
    active_seconds: int
    documents_uploaded: int
    quizzes_completed: int
    quiz_attempts: int
    average_quiz_score: float | None
    streak_days: int


class ActivityEvent(BaseModel):
    kind: Literal["document", "video", "quiz", "tutor"]
    id: UUID
    title: str
    occurred_at: datetime
    attempt_id: UUID | None = None
    score: float | None = None


class Recommendation(BaseModel):
    kind: Literal["review_topic", "review_attempt", "practice_pdf", "practice_video", "review_cards", "add_pdf"]
    topic: str | None = None
    subject: str | None = None
    quiz_id: UUID | None = None
    attempt_id: UUID | None = None
    document_id: UUID | None = None
    source_type: Literal["pdf", "video", "youtube"] | None = None
    due_cards: int = 0
    accuracy: float | None = None
    answered_count: int = 0


class Dashboard(BaseModel):
    date: date
    metrics: DashboardMetrics
    weak_topics: list[TopicProgress]
    recent_activity: list[ActivityEvent]
    upcoming_tasks: list[UpcomingTask]
    recommendation: Recommendation
