from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import CurrentUser, Db, check_origin
from app.core.rate_limit import rate_limit
from app.schemas.quizzes import AttemptResult, AttemptSubmission, DailyReview, GenerateQuiz, QuizList, QuizView, ResultsView
from app.services import quizzes

router = APIRouter(prefix="/api/quizzes", tags=["Quizzes"], dependencies=[Depends(check_origin)])


@router.post("/generate", status_code=201, dependencies=[Depends(rate_limit("quiz_generation", 20, 600))])
def generate_quiz(data: GenerateQuiz, db: Db, user: CurrentUser) -> QuizView:
    return quizzes.create_quiz(db, user.id, data)


@router.get("")
def index(db: Db, user: CurrentUser, page: Annotated[int, Query(ge=1, le=2000)] = 1,
          per_page: Annotated[int, Query(ge=1, le=50)] = 12) -> QuizList:
    return quizzes.list_quizzes(db, user.id, page, per_page)


@router.get("/daily-review")
def daily_review(db: Db, user: CurrentUser) -> DailyReview:
    return quizzes.daily_review(db, user.id)


@router.get("/{quiz_id}")
def detail(quiz_id: UUID, db: Db, user: CurrentUser) -> QuizView:
    return quizzes.detail(db, user.id, quiz_id)


@router.post("/{quiz_id}/submit", dependencies=[Depends(rate_limit("quiz_submit", 50, 600))])
def submit(quiz_id: UUID, data: AttemptSubmission, db: Db, user: CurrentUser) -> AttemptResult:
    return quizzes.submit(db, user.id, quiz_id, data)


@router.get("/{quiz_id}/results")
def results(quiz_id: UUID, db: Db, user: CurrentUser, attempt_id: UUID | None = None,
            page: Annotated[int, Query(ge=1, le=2000)] = 1,
            per_page: Annotated[int, Query(ge=1, le=30)] = 10) -> ResultsView:
    return quizzes.results(db, user.id, quiz_id, attempt_id, page, per_page)
