from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StringConstraints, field_validator, model_validator

from app.schemas.chat import Citation

QuestionType = Literal["mcq", "true_false", "short_answer"]
Difficulty = Literal["beginner", "intermediate", "advanced"]
Language = Literal["en", "hi"]

Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
AnswerText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1200)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=720)]


class GenerateQuiz(BaseModel):
    document_id: UUID
    subject: Subject
    topic: Topic | None = None
    count: Annotated[StrictInt, Field(ge=1, le=15)] = 5
    difficulty: Difficulty = "beginner"
    question_type: QuestionType = "mcq"
    language: Language = "en"
    source_page: Annotated[StrictInt, Field(ge=1, le=2147483647)] | None = None
    source_start: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def validate_source_location(self):
        if self.source_start is not None and self.source_page is None:
            raise ValueError("A cited timestamp requires a source page.")
        return self


class AttemptSubmission(BaseModel):
    submission_id: UUID
    answers: dict[UUID, AnswerText] = Field(default_factory=dict, max_length=15)


class OptionView(BaseModel):
    id: str
    text: str


class QuestionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    position: int
    text: str
    options: list[OptionView]


class QuizSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    source_filename: str
    subject: str
    topic: str | None
    difficulty: Difficulty
    question_type: QuestionType
    language: Language
    question_count: int
    created_at: datetime
    attempt_count: int = 0


class QuizView(QuizSummary):
    questions: list[QuestionView]


class QuizList(BaseModel):
    items: list[QuizSummary]
    has_more: bool


class AttemptSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    correct_count: int
    total_questions: int
    submitted_at: datetime

    @field_validator("submitted_at")
    @classmethod
    def normalize_submission_time(cls, value: datetime) -> datetime:
        return value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)


class AnswerReview(BaseModel):
    question: QuestionView
    submitted_answer: str | None
    correct_answer: str
    is_correct: bool
    explanation: str
    feedback: str | None
    citation: Citation | None


class DailyReviewItem(BaseModel):
    quiz_id: UUID
    subject: str
    topic: str | None
    answer: AnswerReview


class DailyReview(BaseModel):
    items: list[DailyReviewItem]
    has_more: bool


class AttemptResult(BaseModel):
    attempt: AttemptSummary
    answers: list[AnswerReview]


class ResultsView(BaseModel):
    attempts: list[AttemptSummary]
    result: AttemptResult | None
    has_more: bool


class GeneratedQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: ShortText
    source_id: str = Field(min_length=1, max_length=12)
    explanation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1400)]
    options: list[ShortText] = Field(default_factory=list, max_length=4)
    correct_option: StrictInt | None = None
    correct_boolean: StrictBool | None = None
    correct_text: ShortText | None = None
    accepted_answers: list[ShortText] = Field(default_factory=list, max_length=8)
    rubric: ShortText | None = None


class GeneratedQuiz(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questions: list[GeneratedQuestion] = Field(min_length=1, max_length=15)


class QuestionGrade(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    correct: StrictBool
    feedback: ShortText


class BatchGrades(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grades: list[QuestionGrade] = Field(min_length=1, max_length=15)
