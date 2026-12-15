from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import CurrentUser, Db, check_origin
from app.core.rate_limit import rate_limit
from app.schemas.flashcards import (
    CardList, CardMode, CardView, DeckList, DeckView, EditDeck, FavoriteCard, GenerateDeck, ReviewCard, ReviewList, ReviewView,
)
from app.services import flashcards, study_activity

router = APIRouter(prefix="/api/flashcards", tags=["Flashcards"], dependencies=[Depends(check_origin)])
Page = Annotated[int, Query(ge=1, le=2000)]
PerPage = Annotated[int, Query(ge=1, le=50)]


@router.post("/generate", status_code=201, dependencies=[Depends(rate_limit("flashcard_generation", 20, 600))])
def generate(data: GenerateDeck, db: Db, user: CurrentUser) -> DeckView:
    return flashcards.create_deck(db, user.id, data, study_activity.utc_now())


@router.get("/decks")
def decks(db: Db, user: CurrentUser, page: Page = 1, per_page: PerPage = 12) -> DeckList:
    return flashcards.list_decks(db, user.id, page, per_page, study_activity.utc_now())


@router.get("/decks/{deck_id}")
def detail(deck_id: UUID, db: Db, user: CurrentUser) -> DeckView:
    return flashcards.read_deck(db, user.id, deck_id, study_activity.utc_now())


@router.patch("/decks/{deck_id}")
def rename(deck_id: UUID, data: EditDeck, db: Db, user: CurrentUser) -> DeckView:
    return flashcards.rename_deck(db, user.id, deck_id, data.title, study_activity.utc_now())


@router.delete("/decks/{deck_id}", status_code=204)
def delete(deck_id: UUID, db: Db, user: CurrentUser) -> Response:
    flashcards.remove_deck(db, user.id, deck_id)
    return Response(status_code=204)


@router.get("")
def index(db: Db, user: CurrentUser, deck_id: UUID | None = None, mode: CardMode = "due",
          page: Page = 1, per_page: PerPage = 20) -> CardList:
    return flashcards.list_cards(db, user.id, deck_id, mode, page, per_page, study_activity.utc_now())


@router.patch("/{flashcard_id}")
def favorite(flashcard_id: UUID, data: FavoriteCard, db: Db, user: CurrentUser) -> CardView:
    return flashcards.update_favorite(db, user.id, flashcard_id, data.favorite, study_activity.utc_now())


@router.post("/{flashcard_id}/review")
def review(flashcard_id: UUID, data: ReviewCard, db: Db, user: CurrentUser) -> ReviewView:
    return flashcards.review_card(db, user.id, flashcard_id, data, study_activity.utc_now())


@router.get("/{flashcard_id}/reviews")
def history(flashcard_id: UUID, db: Db, user: CurrentUser, page: Page = 1, per_page: PerPage = 10) -> ReviewList:
    return flashcards.review_history(db, user.id, flashcard_id, page, per_page)
