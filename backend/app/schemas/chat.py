from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Rating = Literal["helpful", "unhelpful"]
AnswerKind = Literal["grounded", "general", "insufficient", "image"]


class SessionTitle(BaseModel):
    title: Title = "New conversation"


class SessionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    updated_at: datetime
    message_count: int


class SessionList(BaseModel):
    items: list[SessionView]
    has_more: bool


class SendQuestion(BaseModel):
    text: Question
    language: Literal["en", "hi"] = "en"
    difficulty: Literal["beginner", "intermediate", "advanced"] = "beginner"
    style: Literal["simple", "examples", "technical", "steps"] = "steps"
    length: Literal["short", "standard", "detailed"] = "standard"
    scope: Literal["library", "selected", "general"] = "library"
    source_strategy: Literal["search", "overview", "text"] = "search"
    document_ids: list[UUID] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.source_strategy != "search" and self.scope != "selected":
            raise ValueError("Choose one or more study sources to use extracted text.")
        if self.scope == "selected" and not self.document_ids:
            raise ValueError("Choose at least one study source.")
        if self.scope != "selected" and self.document_ids:
            raise ValueError("Choose Selected sources to attach source IDs.")
        if len(self.document_ids) != len(set(self.document_ids)):
            raise ValueError("Select each study source once.")
        return self


class Citation(BaseModel):
    document_id: UUID
    filename: str
    page_number: int = Field(ge=1)
    available: bool = True
    start_seconds: float | None = None
    end_seconds: float | None = None


class MessageView(BaseModel):
    id: UUID
    position: int
    role: Literal["user", "assistant"]
    text: str
    answer_kind: AnswerKind | None
    citations: list[Citation]
    follow_ups: list[str] = Field(default_factory=list)
    rating: Rating | None = None
    created_at: datetime


class Conversation(BaseModel):
    session: SessionView
    messages: list[MessageView]
    has_older: bool


class Turn(BaseModel):
    session: SessionView
    messages: list[MessageView]


class Feedback(BaseModel):
    rating: Rating | None


class SourceView(BaseModel):
    id: UUID
    filename: str
    index_status: Literal["queued", "indexing", "ready", "error", "unavailable", "extracting", "failed"]


class TutorStatus(BaseModel):
    tutor_available: bool
    retrieval_available: bool
    vision_available: bool = False
    backup_available: bool = False


class SourceList(BaseModel):
    items: list[SourceView]
    has_more: bool
