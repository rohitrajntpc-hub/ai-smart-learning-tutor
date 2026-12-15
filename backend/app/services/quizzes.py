import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.documents import Document
from app.models.quizzes import Quiz, QuizAnswer, QuizAttempt, QuizQuestion
from app.schemas.chat import Citation
from app.schemas.quizzes import (
    AnswerReview, AttemptResult, AttemptSubmission, AttemptSummary, DailyReview, DailyReviewItem, GenerateQuiz, QuestionView,
    QuizList, QuizSummary, QuizView, ResultsView,
)
from app.services.ai_providers import chat_provider, embedding_spec
from app.services.documents import document_view
from app.services.learning_progress import record_attempt, resolve_topic
from app.services.quiz_ai import draft_questions, grade_short_answers, normalize_answer
from app.services.retrieval import cited_source, study_excerpts


def owned_quiz(db: Session, owner_id: UUID, quiz_id: UUID) -> Quiz:
    quiz = db.scalar(select(Quiz).where(Quiz.id == quiz_id, Quiz.owner_id == owner_id))
    if quiz is None:
        raise AppError(404, "quiz_not_found", "That quiz is unavailable.")
    return quiz


def questions_for(db: Session, quiz_id: UUID) -> list[QuizQuestion]:
    return list(db.scalars(select(QuizQuestion).where(QuizQuestion.quiz_id == quiz_id).order_by(QuizQuestion.position)))


def quiz_view(quiz: Quiz, questions: list[QuizQuestion], attempt_count: int = 0) -> QuizView:
    summary = QuizSummary.model_validate(quiz)
    summary.attempt_count = attempt_count
    return QuizView(**summary.model_dump(), questions=[QuestionView.model_validate(question) for question in questions])


def create_quiz(db: Session, owner_id: UUID, data: GenerateQuiz) -> QuizView:
    document = document_view(db, owner_id, data.document_id)
    if document.status != "ready":
        raise AppError(409, "quiz_source_not_ready", "Choose a study source that has finished processing.")
    filename = document.filename
    provider = chat_provider()
    if provider is None:
        raise AppError(503, "quiz_provider_unavailable", "Configure the AI provider in the project .env to generate a quiz.")
    if data.source_page is not None:
        sources = cited_source(db, document, data.source_page, data.source_start)
    else:
        sources = study_excerpts(db, document, embedding_spec(), data.topic)
    db.rollback()
    if not sources:
        if data.source_page is not None:
            raise AppError(422, "quiz_citation_unavailable", "This cited section has no readable text. Choose another source or practice the whole source.")
        raise AppError(422, "quiz_source_insufficient", "No relevant text was found. Try a broader topic or choose another study source.")
    draft = draft_questions(db, owner_id, provider, data, sources)
    # Serialize the final save with document deletion after the remote call.
    current_document = db.scalar(select(Document.id).where(
        Document.id == data.document_id, Document.owner_id == owner_id, Document.status == "ready",
    ).with_for_update())
    if current_document is None:
        raise AppError(409, "quiz_source_changed", "The study source was removed while the quiz was being generated.")
    topic_id = resolve_topic(db, owner_id, data.subject, data.topic)
    quiz = Quiz(owner_id=owner_id, document_id=current_document, topic_id=topic_id, source_filename=filename, subject=data.subject,
                topic=data.topic, difficulty=data.difficulty, question_type=data.question_type, language=data.language,
                question_count=len(draft))
    db.add(quiz)
    db.flush()
    questions = [
        QuizQuestion(quiz_id=quiz.id, position=index, text=item.text, options=item.options,
                     correct_answer=item.correct_answer, accepted_answers=item.accepted_answers, rubric=item.rubric,
                     explanation=item.explanation, source_page=item.source_page,
                     start_seconds=item.start_seconds, end_seconds=item.end_seconds)
        for index, item in enumerate(draft, 1)
    ]
    db.add_all(questions)
    db.flush()
    view = quiz_view(quiz, questions)
    db.commit()
    return view


def list_quizzes(db: Session, owner_id: UUID, page: int, per_page: int) -> QuizList:
    attempts = select(func.count(QuizAttempt.id)).where(QuizAttempt.quiz_id == Quiz.id).correlate(Quiz).scalar_subquery()
    rows = db.execute(select(Quiz, attempts).where(Quiz.owner_id == owner_id)
                      .order_by(Quiz.created_at.desc(), Quiz.id.desc()).offset((page - 1) * per_page)
                      .limit(per_page + 1)).all()
    items = [QuizSummary.model_validate(quiz).model_copy(update={"attempt_count": count})
             for quiz, count in rows[:per_page]]
    return QuizList(items=items, has_more=len(rows) > per_page)


def detail(db: Session, owner_id: UUID, quiz_id: UUID) -> QuizView:
    quiz = owned_quiz(db, owner_id, quiz_id)
    count = db.scalar(select(func.count(QuizAttempt.id)).where(QuizAttempt.quiz_id == quiz.id))
    return quiz_view(quiz, questions_for(db, quiz.id), count or 0)


@dataclass(frozen=True)
class Grade:
    question_id: UUID
    submitted: str | None
    correct: bool
    feedback: str | None = None


def score(db: Session, owner_id: UUID, language: str, questions: list[QuizQuestion],
          answers: dict[UUID, str]) -> list[Grade]:
    grades: list[Grade] = []
    uncertain: list[dict] = []
    for question in questions:
        value = answers.get(question.id) or None
        if value is None:
            grades.append(Grade(question.id, None, False))
        elif question.options:
            grades.append(Grade(question.id, value, value == question.correct_answer))
        elif normalize_answer(value) in {normalize_answer(item) for item in question.accepted_answers}:
            grades.append(Grade(question.id, value, True))
        else:
            uncertain.append({
                "id": str(question.id), "question": question.text, "rubric": question.rubric,
                "reference_answer": question.correct_answer, "student_answer": value,
            })
    db.rollback()
    if uncertain:
        provider = chat_provider()
        if provider is None:
            raise AppError(503, "grader_unavailable",
                           "Configure the AI provider to grade written answers. Your submission can be retried.")
        judged = grade_short_answers(db, owner_id, provider, language, uncertain)
        grades.extend(Grade(key, answers[key], item.correct, item.feedback) for key, item in judged.items())
    return grades


def existing_attempt(db: Session, quiz_id: UUID, submission_id: UUID, digest: str) -> QuizAttempt | None:
    attempt = db.scalar(select(QuizAttempt).where(
        QuizAttempt.quiz_id == quiz_id, QuizAttempt.submission_id == submission_id,
    ))
    if attempt is not None and attempt.answer_digest != digest:
        raise AppError(409, "submission_conflict", "That submission ID is already associated with different answers.")
    return attempt


def submit(db: Session, owner_id: UUID, quiz_id: UUID, body: AttemptSubmission) -> AttemptResult:
    quiz = owned_quiz(db, owner_id, quiz_id)
    language, topic_id = quiz.language, quiz.topic_id
    questions = questions_for(db, quiz_id)
    by_id = {question.id: question for question in questions}
    for question_id, answer in body.answers.items():
        if question_id not in by_id:
            raise AppError(422, "invalid_quiz_question", "One answer does not belong to this quiz.")
        options = by_id[question_id].options
        if answer and options and answer not in {option["id"] for option in options}:
            raise AppError(422, "invalid_quiz_option", "Choose one of the options shown for that question.")
    answers = {key: answer for key, answer in body.answers.items() if answer}
    digest = hashlib.sha256(json.dumps({str(key): value for key, value in answers.items()},
                                       sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    previous = existing_attempt(db, quiz_id, body.submission_id, digest)
    if previous is not None:
        return result_view(db, quiz, previous)
    grades = score(db, owner_id, language, questions, answers)
    attempt = QuizAttempt(quiz_id=quiz_id, submission_id=body.submission_id, answer_digest=digest,
                          correct_count=sum(grade.correct for grade in grades), total_questions=len(grades),
                          submitted_at=datetime.now(UTC))
    db.add(attempt)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        winner = existing_attempt(db, quiz_id, body.submission_id, digest)
        if winner is None:
            raise
        return result_view(db, owned_quiz(db, owner_id, quiz_id), winner)
    db.add_all([QuizAnswer(attempt_id=attempt.id, question_id=grade.question_id, submitted_answer=grade.submitted,
                           is_correct=grade.correct, feedback=grade.feedback) for grade in grades])
    db.flush()
    if topic_id is not None:
        record_attempt(db, topic_id, attempt.total_questions, sum(grade.submitted is not None for grade in grades),
                       attempt.correct_count, attempt.submitted_at)
    result = result_view(db, owned_quiz(db, owner_id, quiz_id), attempt)
    db.commit()
    return result


def result_view(db: Session, quiz: Quiz, attempt: QuizAttempt) -> AttemptResult:
    rows = db.execute(select(QuizQuestion, QuizAnswer).join(
        QuizAnswer, QuizAnswer.question_id == QuizQuestion.id,
    ).where(QuizAnswer.attempt_id == attempt.id, QuizQuestion.quiz_id == quiz.id)
        .order_by(QuizQuestion.position)).all()
    source_available = quiz.document_id is not None and db.scalar(select(Document.id).where(
        Document.id == quiz.document_id, Document.owner_id == quiz.owner_id, Document.status != "deleting",
    )) is not None
    answers = [answer_review(quiz, question, answer, source_available) for question, answer in rows]
    return AttemptResult(attempt=AttemptSummary.model_validate(attempt), answers=answers)


def answer_review(quiz: Quiz, question: QuizQuestion, answer: QuizAnswer, source_available: bool) -> AnswerReview:
    citation = None
    if source_available and quiz.document_id is not None:
        citation = Citation(document_id=quiz.document_id, filename=quiz.source_filename, page_number=question.source_page,
                            start_seconds=question.start_seconds, end_seconds=question.end_seconds)
    return AnswerReview(
        question=QuestionView.model_validate(question), correct_answer=question.correct_answer,
        submitted_answer=answer.submitted_answer, is_correct=answer.is_correct, feedback=answer.feedback,
        explanation=question.explanation, citation=citation,
    )


def daily_review(db: Session, owner_id: UUID) -> DailyReview:
    latest_attempt = select(QuizAttempt.id).where(QuizAttempt.quiz_id == Quiz.id).order_by(
        QuizAttempt.submitted_at.desc(), QuizAttempt.id.desc(),
    ).limit(1).correlate(Quiz).scalar_subquery()
    source_available = select(Document.id).where(
        Document.id == Quiz.document_id, Document.owner_id == owner_id, Document.status != "deleting",
    ).exists()
    limit = 5
    rows = db.execute(
        select(Quiz, QuizQuestion, QuizAnswer, source_available).select_from(Quiz)
        .join(QuizAttempt, QuizAttempt.id == latest_attempt)
        .join(QuizAnswer, QuizAnswer.attempt_id == QuizAttempt.id)
        .join(QuizQuestion, (QuizQuestion.id == QuizAnswer.question_id) & (QuizQuestion.quiz_id == Quiz.id))
        .where(Quiz.owner_id == owner_id, QuizAnswer.is_correct.is_(False))
        .order_by(QuizAttempt.submitted_at, Quiz.id, QuizQuestion.position).limit(limit + 1)
    ).all()
    return DailyReview(items=[
        DailyReviewItem(quiz_id=quiz.id, subject=quiz.subject, topic=quiz.topic,
                        answer=answer_review(quiz, question, answer, available))
        for quiz, question, answer, available in rows[:limit]
    ], has_more=len(rows) > limit)


def results(db: Session, owner_id: UUID, quiz_id: UUID, attempt_id: UUID | None,
            page: int, per_page: int) -> ResultsView:
    quiz = owned_quiz(db, owner_id, quiz_id)
    query = select(QuizAttempt).where(QuizAttempt.quiz_id == quiz_id)
    ordered = query.order_by(QuizAttempt.submitted_at.desc(), QuizAttempt.id.desc())
    rows = list(db.scalars(ordered.offset((page - 1) * per_page).limit(per_page + 1)))
    if attempt_id is not None:
        selected = db.scalar(query.where(QuizAttempt.id == attempt_id))
        if selected is None:
            raise AppError(404, "attempt_not_found", "That quiz attempt is unavailable.")
    else:
        selected = (rows[0] if rows else None) if page == 1 else db.scalar(ordered.limit(1))
    return ResultsView(attempts=[AttemptSummary.model_validate(item) for item in rows[:per_page]],
                       has_more=len(rows) > per_page, result=result_view(db, quiz, selected) if selected else None)
