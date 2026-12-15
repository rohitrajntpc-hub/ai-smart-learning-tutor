import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk
from app.services import flashcards, study_activity
from app.services.ai_providers import Completion, Provider

NOW = datetime(2026, 12, 14, 10, tzinfo=UTC)
PLANS = "/api/learning/study-plans"


def student(client, email):
    result = client.post("/api/auth/register", json={"name": "Reader", "email": email, "password": "a-study-test-password"})
    assert result.status_code == 201
    return UUID(result.json()["user"]["id"]), {"Authorization": "Bearer " + result.json()["access_token"]}


def test_roadmap_creation_edit_rebuild_and_ownership(client, monkeypatch):
    monkeypatch.setattr(study_activity, "utc_now", lambda: NOW)
    _, owner = student(client, "plan@example.com")
    _, stranger = student(client, "plan-other@example.com")
    created = client.post(PLANS, headers=owner, json={
        "goal": "Review for biology", "subject": "Biology", "daily_minutes": 55,
        "target_date": "2026-12-21", "weekdays": [1, 3], "timezone": "Asia/Kolkata",
    })
    assert created.status_code == 201, created.text
    view = created.json()
    assert view["total_tasks"] == 6
    assert {task["due_date"] for task in view["tasks"]} == {"2026-12-14", "2026-12-16", "2026-12-21"}
    assert sum(task["duration_minutes"] for task in view["tasks"] if task["due_date"] == "2026-12-14") == 55
    path = f'{PLANS}/{view["id"]}'
    task_id = view["tasks"][0]["id"]
    assert client.get(path, headers=stranger).status_code == 404
    assert client.patch(path + "/tasks/" + task_id, headers=stranger, json={"completed": True}).status_code == 404
    task = client.patch(path + "/tasks/" + task_id, headers=owner, json={"title": "Review chapter 2", "completed": True})
    assert task.json()["completed_tasks"] == 1
    changed = client.patch(path, headers=owner, json={"daily_minutes": 35, "weekdays": [1]})
    assert changed.status_code == 200, changed.text
    assert any(item["id"] == task_id and item["title"] == "Review chapter 2" and item["completed_at"]
               for item in changed.json()["tasks"])
    assert not any(item["due_date"] == "2026-12-16" for item in changed.json()["tasks"])
    assert client.post(path + "/tasks", headers=owner, json={
        "title": "Custom practice", "due_date": "2026-12-22", "duration_minutes": 10,
    }).status_code == 422
    dashboard = client.get("/api/analytics/dashboard", headers=owner).json()
    assert dashboard["metrics"]["streak_days"] == 1 and dashboard["upcoming_tasks"]
    assert client.get(PLANS, headers=stranger).json()["items"] == []
    assert client.delete(path, headers=owner).status_code == 204


def test_flashcard_due_queue_history_favorites_and_safe_replays(client, database, monkeypatch):
    clock = [NOW]
    monkeypatch.setattr(study_activity, "utc_now", lambda: clock[0])
    owner_id, owner = student(client, "cards@example.com")
    _, stranger = student(client, "cards-other@example.com")
    with Session(database) as db:
        document = Document(owner_id=owner_id, filename="Cells.pdf", status="ready", size_bytes=50, page_count=2)
        db.add(document)
        db.flush()
        source = str(document.id)
        db.add(DocumentChunk(document_id=document.id, page_number=2, position=0, content="A membrane controls passage."))
        db.commit()
    monkeypatch.setattr(flashcards, "chat_provider", lambda: Provider("openai-compatible", "card-fixture", "http://localhost:1", ""))
    monkeypatch.setattr(flashcards, "generate", lambda *_: Completion(json.dumps({"cards": [
        {"front": "What controls passage?", "back": "A membrane.", "source_id": "S1"},
    ]}), 1, 1))
    body = {"document_id": source, "title": "Cells", "count": 1}
    assert client.post("/api/flashcards/generate", headers=stranger, json=body).status_code == 404
    deck = client.post("/api/flashcards/generate", headers=owner, json=body)
    assert deck.status_code == 201, deck.text
    deck_id = deck.json()["id"]
    next_activity = client.get("/api/analytics/dashboard?timezone=UTC", headers=owner).json()["recommendation"]
    assert next_activity["kind"] == "review_cards"
    assert next_activity["due_cards"] == 1
    assert client.get(f"/api/flashcards/decks/{deck_id}", headers=stranger).status_code == 404
    card = client.get("/api/flashcards", headers=owner, params={"deck_id": deck_id}).json()["items"][0]
    assert card["citation"]["page_number"] == 2 and card["favorite"] is False
    url = "/api/flashcards/" + card["id"]
    assert client.patch(url, headers=stranger, json={"favorite": True}).status_code == 404
    assert client.patch(url, headers=owner, json={"favorite": True}).json()["favorite"]
    review = {"submission_id": str(uuid4()), "rating": "medium"}
    first = client.post(url + "/review", headers=owner, json=review)
    assert first.status_code == 200, first.text
    assert first.json()["interval_days"] == 1
    assert client.post(url + "/review", headers=owner, json=review).json() == first.json()
    assert client.post(url + "/review", headers=owner, json={**review, "rating": "easy"}).status_code == 409
    assert client.get("/api/flashcards", headers=owner).json()["items"] == []
    assert len(client.get("/api/flashcards", headers=owner, params={"mode": "favorites"}).json()["items"]) == 1
    clock[0] += timedelta(days=1)
    second = client.post(url + "/review", headers=owner, json={"submission_id": str(uuid4()), "rating": "easy"})
    assert second.json()["interval_days"] == 6
    assert len(client.get(url + "/reviews", headers=owner).json()["items"]) == 2
    assert client.get(url + "/reviews", headers=stranger).status_code == 404
    assert flashcards.next_schedule("difficult", 5, 132, 50) == flashcards.Schedule(0, 130, 1)
