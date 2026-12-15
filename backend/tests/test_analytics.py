import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk
from app.models.learning import StudyActivity
from app.models.quizzes import Quiz, QuizAnswer, QuizAttempt, QuizQuestion
from app.services import quiz_ai, quizzes, study_activity
from app.services.ai_providers import Completion, Provider
from app.services.learning_progress import record_attempt, resolve_topic

BASE = "/api/analytics"
LEARNING = "/api/learning"
NOW = datetime(2026, 12, 13, 18, 32, tzinfo=UTC)
PROVIDER = Provider("openai-compatible", "analytics-test", "http://localhost:1/v1", "")


def student(client, name):
    response = client.post("/api/auth/register", json={
        "name": name, "email": f"{name.lower()}@example.com", "password": "an-analytics-test-password",
    })
    assert response.status_code == 201
    return UUID(response.json()["user"]["id"]), {"Authorization": "Bearer " + response.json()["access_token"]}


def test_empty_dashboard_exposes_only_real_values(client, monkeypatch):
    monkeypatch.setattr(study_activity, "utc_now", lambda: NOW)
    _, headers = student(client, "Reader")
    assert client.get(BASE + "/dashboard").status_code == 401
    dashboard = client.get(BASE + "/dashboard?timezone=Asia/Kolkata", headers=headers).json()
    assert dashboard["date"] == "2026-12-14"
    assert dashboard["metrics"] == {
        "active_seconds": 0, "documents_uploaded": 0, "quizzes_completed": 0,
        "quiz_attempts": 0, "average_quiz_score": None, "streak_days": 0,
    }
    assert dashboard["recommendation"]["kind"] == "add_pdf"
    assert dashboard["recent_activity"] == dashboard["weak_topics"] == []
    report = client.get(BASE + "/performance?days=7&timezone=Asia/Kolkata", headers=headers).json()
    assert len(report["points"]) == 7 and all(point["average_score"] is None for point in report["points"])
    assert report["change"] is None
    assert client.get(BASE + "/dashboard?timezone=No%2FSuchZone", headers=headers).status_code == 422


def test_activity_batches_are_deduplicated_and_use_the_local_day(client, database, monkeypatch):
    monkeypatch.setattr(study_activity, "utc_now", lambda: NOW)
    owner, headers = student(client, "Reader")
    _, other_headers = student(client, "Outsider")
    before_midnight = int(datetime(2026, 12, 13, 18, 29, 30, tzinfo=UTC).timestamp())
    after_midnight = before_midnight + 30
    now = int(NOW.timestamp())
    windows = [
        {"start": before_midnight, "active_seconds": 12},
        {"start": before_midnight, "active_seconds": 20},
        {"start": after_midnight, "active_seconds": 10},
        {"start": now, "active_seconds": 25},
        {"start": now + 30, "active_seconds": 30},
        {"start": now - 1230, "active_seconds": 30},
    ]
    for _ in range(2):
        response = client.post(LEARNING + "/activity", headers=headers, json={"windows": windows})
        assert response.json() == {"accepted": 2}
    overlap = [{"start": before_midnight, "active_seconds": 22}, {"start": after_midnight, "active_seconds": 7}]
    assert client.post(LEARNING + "/activity", headers=headers, json={"windows": overlap}).status_code == 200
    assert client.post(LEARNING + "/activity", headers=headers,
                       json={"windows": [{"start": after_midnight + 1, "active_seconds": 20}]}).status_code == 422
    local = client.get(BASE + "/dashboard?timezone=Asia/Kolkata", headers=headers).json()
    assert local["metrics"]["active_seconds"] == 32 and local["metrics"]["streak_days"] == 2
    performance = client.get(BASE + "/performance?days=7&timezone=Asia/Kolkata", headers=headers).json()
    assert performance["points"][-2]["active_seconds"] == 22
    assert performance["points"][-1]["active_seconds"] == 10
    assert client.get(BASE + "/dashboard", headers=other_headers).json()["metrics"]["active_seconds"] == 0
    with Session(database) as db:
        assert len(db.scalars(select(StudyActivity).where(StudyActivity.user_id == owner)).all()) == 2


def test_quiz_submissions_roll_up_once_across_normalized_subjects(client, database, monkeypatch):
    owner, headers = student(client, "Reader")
    _, other_headers = student(client, "Outsider")
    with Session(database) as db:
        document = Document(owner_id=owner, filename="Biology.pdf", status="ready", size_bytes=8, page_count=1)
        db.add(document)
        db.flush()
        doc_id = document.id
        db.add(DocumentChunk(document_id=doc_id, page_number=1, position=0, content="Water crosses cell membranes."))
        db.commit()
    monkeypatch.setattr(quizzes, "chat_provider", lambda: PROVIDER)
    monkeypatch.setattr(quizzes, "embedding_spec", lambda: None)
    generated = {"questions": [
        {"text": text, "source_id": "S1", "options": ["Sugar", "Water", "Fiber", "Air"], "correct_option": 1,
         "explanation": "Water is the moving liquid."}
        for text in ("What crosses the membrane?", "Which listed substance moves by osmosis?")
    ]}
    monkeypatch.setattr(quiz_ai, "generate", lambda *_: Completion(json.dumps(generated), 10, 10))
    last = None
    for index, (subject, topic) in enumerate([("Biology", "Cell membranes"), ("BIOLOGY", "cell   MEMBRANES")]):
        created = client.post("/api/quizzes/generate", headers=headers, json={
            "document_id": str(doc_id), "subject": subject, "topic": topic, "count": 2,
        })
        assert created.status_code == 201, created.text
        quiz = created.json()
        payload = {"submission_id": str(uuid4()), "answers": {
            quiz["questions"][0]["id"]: "B" if index else "A", quiz["questions"][1]["id"]: "A",
        }}
        target = f'/api/quizzes/{quiz["id"]}/submit'
        result = client.post(target, headers=headers, json=payload)
        assert result.status_code == 200
        assert client.post(target, headers=headers, json=payload).json() == result.json()
        last = result.json()["attempt"]["id"]
    weak = client.get(LEARNING + "/weak-topics", headers=headers).json()["items"]
    assert len(weak) == 1
    assert weak[0]["topic"] == "Cell membranes" and weak[0]["confidence"] == "moderate"
    assert weak[0]["answered_count"] == 4 and weak[0]["attempt_count"] == 2 and weak[0]["evidence_accuracy"] == 25
    dashboard = client.get(BASE + "/dashboard", headers=headers).json()
    assert dashboard["recommendation"]["kind"] == "review_topic"
    assert dashboard["recommendation"]["document_id"] == str(doc_id)
    assert last in [event["attempt_id"] for event in dashboard["recent_activity"]]
    assert dashboard["metrics"]["average_quiz_score"] == 25
    assert dashboard["metrics"]["quiz_attempts"] == dashboard["metrics"]["quizzes_completed"] == 2
    assert dashboard["metrics"]["documents_uploaded"] == 1 and dashboard["metrics"]["streak_days"] == 1
    assert len(client.get(BASE + "/subjects", headers=headers).json()["items"]) == 1
    assert client.get(LEARNING + "/progress", headers=other_headers).json()["items"] == []
    assert client.get(BASE + "/dashboard", headers=other_headers).json()["metrics"]["quiz_attempts"] == 0


def historic_attempts(db, owner, subject, name, history):
    topic_id = resolve_topic(db, owner, subject, name)
    quiz = Quiz(owner_id=owner, source_filename="Study.pdf", subject=subject, topic=name,
                topic_id=topic_id, difficulty="beginner", question_type="mcq", language="en", question_count=5)
    db.add(quiz)
    db.flush()
    questions = [QuizQuestion(quiz_id=quiz.id, position=position, text=f"Question {position}", options=[],
                              correct_answer="A", accepted_answers=[], explanation="Explanation.", source_page=1)
                 for position in range(1, 6)]
    db.add_all(questions)
    db.flush()
    for submitted, correct, answered in history:
        attempt = QuizAttempt(quiz_id=quiz.id, submission_id=uuid4(), answer_digest="fixture",
                              correct_count=correct, total_questions=5, submitted_at=submitted)
        db.add(attempt)
        db.flush()
        db.add_all([
            QuizAnswer(attempt_id=attempt.id, question_id=question.id, submitted_answer="A" if index < answered else None,
                       is_correct=index < correct)
            for index, question in enumerate(questions)
        ])
        record_attempt(db, topic_id, 5, answered, correct, submitted)


def test_recent_improvement_and_skipped_answers_change_assessment(client, database, monkeypatch):
    monkeypatch.setattr(study_activity, "utc_now", lambda: NOW)
    owner, headers = student(client, "Reader")
    with Session(database) as db:
        historic_attempts(db, owner, "Biology", "Osmosis", [
            (NOW - timedelta(days=10), 1, 5), (NOW - timedelta(days=8), 1, 5),
            (NOW - timedelta(days=2), 5, 5), (NOW - timedelta(hours=2), 5, 5),
        ])
        historic_attempts(db, owner, "Biology", "Cell walls", [
            (NOW - timedelta(days=1), 0, 0), (NOW - timedelta(hours=1), 0, 0),
        ])
        db.commit()
    items = client.get(LEARNING + "/progress", headers=headers).json()["items"]
    by_topic = {item["topic"]: item for item in items}
    assert by_topic["Osmosis"]["status"] == "strong" and by_topic["Osmosis"]["accuracy"] == 60
    assert by_topic["Osmosis"]["evidence_accuracy"] == 100 and by_topic["Osmosis"]["change"] == 80
    assert by_topic["Cell walls"]["status"] == "insufficient" and by_topic["Cell walls"]["accuracy"] is None
    assert by_topic["Cell walls"]["incorrect_count"] == 0
    assert client.get(LEARNING + "/weak-topics", headers=headers).json()["items"] == []
    report = client.get(BASE + "/performance?days=7", headers=headers).json()
    assert report["average_score"] == 50 and report["comparison_score"] == 20 and report["change"] == 30
    assert report["points"][-1]["attempts"] == 2
    assert report["points"][-1]["average_score"] == 50
    assert len(client.get(LEARNING + "/progress?status=strong", headers=headers).json()["items"]) == 1
