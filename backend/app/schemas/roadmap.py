from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StringConstraints, field_validator

Goal = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
SubjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
DailyMinutes = Annotated[StrictInt, Field(ge=15, le=180)]
TaskMinutes = Annotated[StrictInt, Field(ge=5, le=180)]
StudyDay = Annotated[StrictInt, Field(ge=1, le=7)]


class PlanSchedule(BaseModel):
    weekdays: list[StudyDay] | None = Field(default=None, min_length=1, max_length=7)

    @field_validator("weekdays")
    @classmethod
    def unique_days(cls, days: list[int] | None) -> list[int] | None:
        if days is None:
            return None
        if len(set(days)) != len(days):
            raise ValueError("Choose each study day once.")
        return sorted(days)


class CreatePlan(PlanSchedule):
    goal: Goal
    subject: SubjectName
    daily_minutes: DailyMinutes
    target_date: date
    timezone: Annotated[str, StringConstraints(min_length=1, max_length=80)] = "UTC"


class UpdatePlan(PlanSchedule):
    goal: Goal | None = None
    subject: SubjectName | None = None
    daily_minutes: DailyMinutes | None = None
    target_date: date | None = None


class CreateTask(BaseModel):
    title: TaskTitle
    due_date: date
    duration_minutes: TaskMinutes


class UpdateTask(BaseModel):
    title: TaskTitle | None = None
    due_date: date | None = None
    duration_minutes: TaskMinutes | None = None
    completed: StrictBool | None = None


class TaskView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    due_date: date
    duration_minutes: int
    topic_label: str | None
    kind: Literal["review", "practice", "flashcards", "custom"]
    priority: Literal["normal", "high"]
    document_id: UUID | None
    source_type: Literal["pdf", "video", "youtube"] | None = None
    quiz_id: UUID | None
    completed_at: datetime | None


class PlanSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    goal: str
    subject: str
    daily_minutes: int
    weekdays: list[int]
    timezone: str
    start_date: date
    target_date: date
    total_tasks: int = 0
    completed_tasks: int = 0


class PlanView(PlanSummary):
    tasks: list[TaskView]
    today: date


class Plans(BaseModel):
    items: list[PlanSummary]
    has_more: bool


class UpcomingTask(BaseModel):
    id: UUID
    plan_id: UUID
    title: str
    due_date: date
    duration_minutes: int
