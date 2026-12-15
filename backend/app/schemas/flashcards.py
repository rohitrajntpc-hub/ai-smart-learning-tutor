from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StringConstraints

from app.schemas.chat import Citation

Rating = Literal["easy", "medium", "difficult"]
CardMode = Literal["due", "all", "favorites"]
DeckTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class GenerateDeck(BaseModel):
    document_id: UUID
    title: DeckTitle
    topic: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    count: Annotated[StrictInt, Field(ge=1, le=20)] = 8
    language: Literal["en", "hi"] = "en"


class EditDeck(BaseModel):
    title: DeckTitle


class FavoriteCard(BaseModel):
    favorite: StrictBool


class ReviewCard(BaseModel):
    submission_id: UUID
    rating: Rating


class DeckView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    source_filename: str
    topic: str | None
    card_count: int = 0
    due_count: int = 0
    favorite_count: int = 0


class DeckList(BaseModel):
    items: list[DeckView]
    has_more: bool


class CardView(BaseModel):
    id: UUID
    deck_id: UUID
    deck_title: str
    front: str
    back: str
    favorite: bool
    due: bool
    due_at: datetime
    last_reviewed_at: datetime | None
    citation: Citation | None


class CardList(BaseModel):
    items: list[CardView]
    has_more: bool


class ReviewView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    rating: Rating
    interval_days: int
    due_at: datetime
    reviewed_at: datetime


class ReviewList(BaseModel):
    items: list[ReviewView]
    has_more: bool


class GeneratedCard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=420)]
    back: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=850)]
    source_id: str = Field(min_length=1, max_length=12)


class GeneratedCards(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cards: list[GeneratedCard] = Field(min_length=1, max_length=20)
