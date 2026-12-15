import json
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk
from app.models.quizzes import Quiz, QuizAnswer, QuizAttempt
from app.services import quiz_ai, quizzes
from app.services.ai_providers import Completion, Provider

API = "/api/quizzes"
PROVIDER = Provider("openai-compatible", "quiz-test", "http://127.0.0.1:1/v1", "")


def new_student(client, email):
    response = client.post("/api/auth/register", json={
        "email": email, "name": "Quiz Student", "password": "a-long-exam-password",
    })
    assert response.status_code == 201
    return UUID(response.json()["user"]["id"]), {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def own_source(client, database):
    owner, headers = new_student(client, "quiz-reader@example.com")
    with Session(database) as db:
        document = Document(owner_id=owner, filename="Lab notes.pdf", status="ready", size_bytes=100, page_count=2)
        db.add(document)
        db.flush()
        doc_id = document.id
        db.add(DocumentChunk(document_id=doc_id, page_number=2, position=0,
                             content="Osmosis is the net movement of water through a selective membrane."))
        db.commit()
    return headers, doc_id


def generate(client, source, **overrides):
    headers, doc_id = source
    return client.post(API + "/generate", headers=headers, json={
        "document_id": str(doc_id), "subject": "Biology", "count": 1, **overrides,
    })


def provider_answers(monkeypatch, *questions):
    monkeypatch.setattr(quizzes, "chat_provider", lambda: PROVIDER)
    response = Completion(json.dumps({"questions": questions}, ensure_ascii=False), 22, 40)
    mock = Mock(return_value=response)
    monkeypatch.setattr(quiz_ai, "generate", mock)
    return mock


def mcq(text="What moves through the membrane during osmosis?", **kwargs):
    return {"text": text, "source_id": "S1", "options": ["Salt", "Water", "Sugar", "Fiber"],
            "correct_option": 1, "explanation": "Water moves through the selective membrane.", **kwargs}


def short_question():
    return {"text": "Explain how osmosis occurs.", "source_id": "S1",
            "correct_text": "Water crosses a selective membrane", "accepted_answers": ["पानी झिल्ली से गुजरता है"],
            "rubric": "Mention water moving through a selective membrane.",
            "explanation": "Osmosis is the movement of water through a selective membrane."}


def submission(client, target, headers, answers, submission_id=None):
    return client.post(target + "/submit", headers=headers, json={
        "submission_id": str(submission_id or uuid4()), "answers": answers,
    })


def test_answer_key_is_private_until_attempt_and_retry_is_idempotent(client, own_source, database, monkeypatch):
    headers, _ = own_source
    provider_answers(monkeypatch, mcq(), mcq("Which substance crosses the membrane?"))
    response = generate(client, own_source, count=2)
    assert response.status_code == 201, response.text
    created = response.json()
    target = f'{API}/{created["id"]}'
    open_quiz = client.get(target, headers=headers)
    library = client.get(API, headers=headers)
    assert client.get(target + "/results", headers=headers).json() == {"attempts": [], "result": None, "has_more": False}
    for unread in (response, open_quiz, library):
        for field in ("correct_answer", "correct_option", "accepted_answers", "explanation", "rubric", "source_page"):
            assert field not in unread.text
    ids = [question["id"] for question in created["questions"]]
    assert submission(client, target, headers, {str(uuid4()): "B"}).status_code == 422
    assert submission(client, target, headers, {ids[0]: "Water"}).status_code == 422
    token = uuid4()
    answers = {ids[0]: "B"}
    scored = submission(client, target, headers, answers, token)
    assert scored.status_code == 200, scored.text
    result = scored.json()
    assert result["attempt"]["correct_count"] == 1
    assert result["attempt"]["total_questions"] == 2
    assert result["answers"][0]["correct_answer"] == "B"
    assert result["answers"][0]["citation"]["page_number"] == 2
    assert result["answers"][1]["submitted_answer"] is None
    assert result["answers"][1]["is_correct"] is False
    assert submission(client, target, headers, {ids[1]: "", **answers}, token).json() == result
    assert submission(client, target, headers, {ids[0]: "A"}, token).status_code == 409
    assert client.get(target + "/results", headers=headers).json()["result"] == result
    assert client.get(API, headers=headers).json()["items"][0]["attempt_count"] == 1
    with Session(database) as db:
        assert len(db.scalars(select(QuizAttempt)).all()) == 1
        assert len(db.scalars(select(QuizAnswer)).all()) == 2


def test_quiz_and_attempt_access_is_scoped_to_the_owner(client, own_source, monkeypatch):
    headers, doc_id = own_source
    provider_answers(monkeypatch, mcq())
    quiz = generate(client, own_source).json()
    target = f'{API}/{quiz["id"]}'
    result = submission(client, target, headers, {quiz["questions"][0]["id"]: "B"}).json()
    _, stranger = new_student(client, "quiz-stranger@example.com")
    assert generate(client, (stranger, doc_id)).status_code == 404
    assert client.get(API, headers=stranger).json()["items"] == []
    assert client.get(target, headers=stranger).status_code == 404
    assert client.get(target + "/results", params={"attempt_id": result["attempt"]["id"]}, headers=stranger).status_code == 404
    assert submission(client, target, stranger, {}).status_code == 404


def test_daily_review_uses_only_the_latest_submitted_answers(client, own_source, monkeypatch):
    headers, _ = own_source
    provider_answers(monkeypatch, mcq(), mcq("What is the moving substance?"))
    quiz = generate(client, own_source, count=2).json()
    target = f'{API}/{quiz["id"]}'
    daily = API + "/daily-review"
    first, second = [question["id"] for question in quiz["questions"]]
    assert client.get(daily, headers=headers).json() == {"items": [], "has_more": False}
    assert submission(client, target, headers, {first: "A"}).status_code == 200

    review = client.get(daily, headers=headers).json()
    assert [item["quiz_id"] for item in review["items"]] == [quiz["id"]] * 2
    assert [item["answer"]["submitted_answer"] for item in review["items"]] == ["A", None]
    assert all(item["answer"]["citation"]["page_number"] == 2 for item in review["items"])
    _, stranger = new_student(client, "daily-review-stranger@example.com")
    assert client.get(daily, headers=stranger).json()["items"] == []

    assert submission(client, target, headers, {first: "B", second: "B"}).status_code == 200
    assert client.get(daily, headers=headers).json() == {"items": [], "has_more": False}


def test_quiz_practice_stays_on_the_cited_page_or_timestamp(client, own_source, database, monkeypatch):
    headers, doc_id = own_source
    mock = provider_answers(monkeypatch, mcq())
    with Session(database) as db:
        db.add(DocumentChunk(document_id=doc_id, page_number=1, position=0, content="Unrelated page excerpt"))
        db.commit()

    assert generate(client, own_source, source_page=3).status_code == 422
    assert generate(client, own_source, source_start=12).status_code == 422
    mock.assert_not_called()
    pdf = generate(client, own_source, source_page=2)
    assert pdf.status_code == 201, pdf.text
    assert "Unrelated page excerpt" not in str(mock.call_args)
    assert "selective membrane" in str(mock.call_args)

    with Session(database) as db:
        db.get(Document, doc_id).source_type = "video"
        db.add_all([
            DocumentChunk(document_id=doc_id, page_number=2, position=1, content="Cited timestamp excerpt",
                          start_seconds=12, end_seconds=18),
            DocumentChunk(document_id=doc_id, page_number=2, position=2, content="Different timestamp excerpt",
                          start_seconds=19, end_seconds=23),
        ])
        db.commit()
    video = generate(client, own_source, source_page=2, source_start=12)
    assert video.status_code == 201, video.text
    assert "Cited timestamp excerpt" in str(mock.call_args)
    assert "Different timestamp excerpt" not in str(mock.call_args)
    quiz = video.json()
    attempt = submission(client, f'{API}/{quiz["id"]}', headers, {quiz["questions"][0]["id"]: "B"})
    assert attempt.json()["answers"][0]["citation"]["start_seconds"] == 12


def test_false_answer_and_hindi_choices_use_stable_ids(client, own_source, monkeypatch):
    headers, _ = own_source
    provider_answers(monkeypatch, {"text": "परासरण में नमक झिल्ली से गुजरता है।", "source_id": "S1",
                                   "correct_boolean": False, "explanation": "परासरण में पानी झिल्ली से गुजरता है।"})
    response = generate(client, own_source, question_type="true_false", language="hi")
    assert response.status_code == 201, response.text
    quiz = response.json()
    question = quiz["questions"][0]
    assert question["options"] == [{"id": "true", "text": "सही"}, {"id": "false", "text": "गलत"}]
    result = submission(client, f'{API}/{quiz["id"]}', headers, {question["id"]: "false"}).json()
    assert result["attempt"]["correct_count"] == 1 and result["answers"][0]["correct_answer"] == "false"


def test_short_answer_aliases_and_semantic_grading_retry(client, own_source, database, monkeypatch):
    headers, _ = own_source
    mock = provider_answers(monkeypatch, short_question(), {**short_question(), "text": "Describe the material that moves."})
    quiz = generate(client, own_source, question_type="short_answer", count=2).json()
    target = f'{API}/{quiz["id"]}'
    first, second = [item["id"] for item in quiz["questions"]]
    assert all(item["options"] == [] for item in quiz["questions"])
    token = uuid4()
    answers = {first: " water CROSSES a selective membrane. ", second: "Water can move through the semipermeable barrier."}
    mock.return_value = Completion('{"grades":[{"id":"' + first + '","correct":true,"feedback":"Accepted."}]}', 41, 33)
    assert submission(client, target, headers, answers, token).status_code == 502
    assert client.get(target + "/results", headers=headers).json()["result"] is None
    mock.return_value = Completion('{"grades":[{"id":"' + second + '","correct":true,"feedback":"Matches the rubric."}]}', 41, 33)
    response = submission(client, target, headers, answers, token)
    assert response.status_code == 200, response.text
    assert response.json()["attempt"]["correct_count"] == 2
    assert response.json()["answers"][1]["feedback"] == "Matches the rubric."
    grading_inputs = json.loads(mock.call_args.args[1][1]["content"])["items"]
    assert [item["id"] for item in grading_inputs] == [second]
    with Session(database) as db:
        assert len(db.scalars(select(QuizAttempt)).all()) == 1
    monkeypatch.setattr(quizzes, "chat_provider", lambda: None)
    assert submission(client, target, headers, {first: "पानी झिल्ली से गुजरता है।"}).json()["attempt"]["correct_count"] == 1


@pytest.mark.parametrize("reason", ["missing-citation", "duplicate-question", "invalid-choice"])
def test_invalid_generated_quiz_is_never_saved(client, own_source, database, monkeypatch, reason):
    one, two = mcq(), mcq("How does water move?")
    if reason == "missing-citation":
        two["source_id"] = "FAKE"
    elif reason == "duplicate-question":
        two["text"] = "2. " + one["text"]
    else:
        two["correct_option"] = 4
    provider_answers(monkeypatch, one, two)
    response = generate(client, own_source, count=2)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "invalid_generated_quiz"
    with Session(database) as db:
        assert db.scalar(select(Quiz.id)) is None


def test_removed_pdf_does_not_remove_saved_results(client, own_source, monkeypatch):
    headers, document = own_source
    provider_answers(monkeypatch, mcq())
    quiz = generate(client, own_source).json()
    target = f'{API}/{quiz["id"]}'
    result = submission(client, target, headers, {quiz["questions"][0]["id"]: "B"}).json()
    assert client.delete(f"/api/documents/{document}", headers=headers).status_code == 204
    review = client.get(target + "/results", params={"attempt_id": result["attempt"]["id"]}, headers=headers).json()["result"]
    assert review["attempt"]["id"] == result["attempt"]["id"]
    assert review["answers"][0]["citation"] is None
    assert review["answers"][0]["explanation"] == result["answers"][0]["explanation"]


def test_unconfigured_provider_leaves_library_available(client, own_source, monkeypatch):
    headers, _ = own_source
    monkeypatch.setattr(quizzes, "chat_provider", lambda: None)
    response = generate(client, own_source)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "quiz_provider_unavailable"
    assert client.get(API, headers=headers).json()["items"] == []
