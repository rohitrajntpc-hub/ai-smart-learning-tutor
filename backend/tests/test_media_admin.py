import json
import io
import shutil
import subprocess
import wave
from datetime import UTC, datetime
from uuid import UUID

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.admin import StorageDeletion
from app.models.auth import User
from app.models.documents import Document, IngestionJob
from app.services import chat, study_activity, video_extract
from app.services.ai_providers import Completion, Provider
from app.services.documents import source_path
from app.services.ingestion import claim_next, process_claim

FIXTURE = Provider("openai-compatible", "test-model", "http://127.0.0.1:1/v1", "")


def account(client, email):
    result = client.post("/api/auth/register", json={"email": email, "name": "Reader", "password": "a-test-study-password"})
    assert result.status_code == 201
    return UUID(result.json()["user"]["id"]), {"Authorization": "Bearer " + result.json()["access_token"]}


def test_youtube_captions_have_real_timestamps_and_owner_scope(client, database, tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    owner, headers = account(client, "video@example.com")
    _, outsider = account(client, "video-other@example.com")
    captions = b"WEBVTT\n\n00:00:02.200 --> 00:00:07.500\nWater moves.\n\n00:00:10.000 --> 00:00:14.200\nA membrane controls passage.\n"
    added = client.post("/api/videos/youtube", headers=headers,
                        data={"url": "https://youtu.be/abcdEF_1234", "title": "Biology"},
                        files={"file": ("lesson.vtt", captions, "text/vtt")})
    assert added.status_code == 202, added.text
    key = added.json()["id"]
    assert client.get(f"/api/videos/{key}/status", headers=outsider).status_code == 404
    with Session(database) as db:
        process_claim(db, claim_next(db))
    text = client.get(f"/api/videos/{key}/transcript", headers=headers).json()["items"]
    assert text == [{"start": 2.2, "end": 7.5, "text": "Water moves."},
                    {"start": 10, "end": 14.2, "text": "A membrane controls passage."}]
    assert client.get("/api/documents", headers=headers).json()["items"] == []
    with Session(database) as db:
        from app.services.retrieval import sample_sources
        excerpts = sample_sources(db, db.get(Document, UUID(key)))
        assert excerpts["S2"].citation.start_seconds == 10
    denied = client.post("/api/videos/youtube", headers=headers,
                         files={"url": (None, "https://example.com/watch?v=abcdEF_1234")},
                         )
    assert denied.status_code == 422
    dashboard = client.get('/api/analytics/dashboard?timezone=UTC', headers=headers).json()
    assert dashboard['recommendation']['kind'] == 'practice_video'
    assert dashboard['recommendation']['document_id'] == key


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg is unavailable.")
def test_lecture_uses_ffmpeg_clip_boundaries(tmp_path, monkeypatch):
    file = tmp_path / "lecture.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=64x64:rate=5",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000", "-t", "2",
                    "-c:v", "libx264", "-c:a", "aac", str(file)], check=True, timeout=20)
    monkeypatch.setattr(video_extract, "speech_provider", lambda _: FIXTURE)
    monkeypatch.setattr(video_extract, "transcribe", lambda *args: ("Water moves across a membrane.", []))
    result = video_extract.extract(file, "video", "")
    assert len(result["chunks"]) == 1
    _, _, text, start, end = result["chunks"][0]
    assert text.startswith("Water") and start == 0 and 1.8 <= end <= 2.2
    whisper = Provider("openai-compatible", "whisper-large-v3-turbo", FIXTURE.base_url, "")
    monkeypatch.setattr(video_extract, "speech_provider", lambda _: whisper)

    def timestamped(*args, timestamps=False):
        assert timestamps
        return "Water moves.", [video_extract.Segment(0.5, 1.4, "Water moves.")]

    monkeypatch.setattr(video_extract, "transcribe", timestamped)
    assert video_extract.extract(file, "video", "")["chunks"] == [(1, 0, "Water moves.", 0.5, 1.4)]


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg is unavailable.")
def test_upload_and_retry_lecture_captions_without_transcription(client, database, tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "storage_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "stt_provider", "disabled")
    monkeypatch.setenv("STT_PROVIDER", "disabled")
    _, owner = account(client, "caption-owner@example.com")
    _, outsider = account(client, "caption-other@example.com")
    source = tmp_path / "silent.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=64x64:rate=5",
                    "-t", "2", "-c:v", "libx264", str(source)], check=True, timeout=20)
    video = source.read_bytes()
    files = {"file": ("silent.mp4", video, "video/mp4")}
    missing = client.post("/api/videos/upload", headers=owner, files=files)
    assert missing.status_code == 422
    assert client.get("/api/videos", headers=owner).json()["items"] == []

    wrong = b"WEBVTT\n\n00:00:09.000 --> 00:00:10.000\nWrong lecture.\n"
    added = client.post("/api/videos/upload", headers=owner,
                        files={**files, "captions": ("wrong.vtt", wrong, "text/vtt")})
    assert added.status_code == 202, added.text
    key = UUID(added.json()["id"])
    url = f"/api/videos/{key}"
    with Session(database) as db:
        process_claim(db, claim_next(db))
    assert "matches this video" in client.get(url, headers=owner).json()["error_message"]
    line = "Water moves through a membrane. पानी चलता है।"
    captions = {"captions": ("lecture.srt", f"1\n00:00:00,500 --> 00:00:01,800\n{line}\n".encode(), "application/x-subrip")}
    assert client.post(url + "/captions", files=captions, headers=outsider).status_code == 404
    assert client.post(url + "/captions", files=captions, headers=owner).status_code == 202
    assert client.post(url + "/captions", files=captions, headers=owner).status_code == 409
    with Session(database) as db:
        process_claim(db, claim_next(db))
        assert db.get(IngestionJob, key) is None
    assert client.get(url + "/transcript", headers=owner).json()["items"] == [
        {"start": 0.5, "end": 1.8, "text": line},
    ]
    assert client.get(url + "/file", headers=owner).content == video
    assert client.get(url + "/file", headers=outsider).status_code == 404
    assert client.get(url + "/file").status_code == 401
    assert client.post(url + "/playback", headers=outsider).status_code == 404
    grant = client.post(url + "/playback", headers=owner)
    assert grant.status_code == 204
    assert "HttpOnly" in grant.headers["set-cookie"]
    stream = client.get(url + "/file", headers={"Range": "bytes=5-15"})
    assert stream.status_code == 206
    assert stream.content == video[5:16]
    assert stream.headers["content-range"] == f"bytes 5-15/{len(video)}"
    assert client.get(url + "/file", headers={"Range": "bytes=-7"}).content == video[-7:]
    assert client.head(url + "/file").headers["content-length"] == str(len(video))
    assert client.get(url + "/file", headers={"Range": f"bytes={len(video)}-"}).status_code == 416
    cookie = grant.cookies["tutor_media"]
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + cookie}).status_code == 401
    assert client.delete(url, headers=owner).status_code == 204
    assert client.get(url + "/file").status_code == 404


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg is unavailable.")
def test_youtube_fallback_transcribes_matching_original_audio(client, tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    _, owner = account(client, "audio-owner@example.com")
    _, other = account(client, "audio-other@example.com")
    metadata = {"url": "https://youtu.be/abcdEF_1234", "title": "My lecture"}
    invalid = client.post("/api/videos/youtube", headers=owner, data=metadata,
                          files={"file": ("fake.wav", b"not audio", "audio/wav")})
    assert invalid.status_code == 415

    recording = io.BytesIO()
    with wave.open(recording, "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(bytes(32_000))
    content = recording.getvalue()
    disguised = client.post("/api/videos/youtube", headers=owner, data=metadata,
                            files={"file": ("fake.vtt", content, "text/vtt")})
    assert disguised.status_code == 415
    from app.api.routes import videos
    monkeypatch.setattr(videos, "speech_provider", lambda _: None)
    rejected = client.post("/api/videos/youtube", headers=owner, data=metadata,
                           files={"file": ("lecture.wav", content, "audio/wav")})
    assert rejected.status_code == 422
    monkeypatch.setattr(videos, "speech_provider", lambda _: FIXTURE)
    result = client.post("/api/videos/youtube", headers=owner, data=metadata,
                         files={"file": ("lecture.wav", content, "audio/wav")})
    assert result.status_code == 202
    source = result.json()
    assert source["youtube_id"] == "abcdEF_1234"
    assert source["size_bytes"] == len(content)
    path = "/api/videos/" + source["id"]
    assert client.get(path, headers=other).status_code == 404
    assert client.get(path + "/file", headers=owner).status_code == 404

    monkeypatch.setattr(video_extract, "speech_provider", lambda _: FIXTURE)
    monkeypatch.setattr(video_extract, "transcribe", lambda *args: ("Osmosis moves water.", []))
    stored = source_path(UUID(source["id"]), "youtube")
    assert video_extract.extract(stored, "youtube", source["youtube_id"])["chunks"] == [
        (1, 0, "Osmosis moves water.", 0.0, 2.0),
    ]


def test_vision_audio_and_reports_are_private(client, database, monkeypatch):
    from app.api.routes import voice
    from app.services import speech

    user_id, headers = account(client, "vision@example.com")
    staff_id, staff = account(client, "staff@example.com")
    with Session(database) as db:
        db.get(User, staff_id).role = "admin"
        db.commit()
    monkeypatch.setattr(chat, "vision_provider", lambda: FIXTURE)
    captured = []
    def completion(provider, messages, limit):
        captured.extend(messages)
        return Completion(json.dumps({"answer": "This shows a membrane.", "source_ids": []}), 10, 10)
    monkeypatch.setattr(chat, "generate", completion)
    session = client.post("/api/chat/sessions", headers=headers, json={}).json()["id"]
    path = f"/api/chat/sessions/{session}"
    with io.BytesIO() as output:
        Image.new("RGB", (32, 24), "white").save(output, format="PNG")
        picture = output.getvalue()
    answered = client.post(path + "/messages", headers=headers,
                           data={"question": '{"text":"Explain this diagram."}'},
                           files={"file": ("diagram.png", picture, "image/png")})
    assert answered.status_code == 201, answered.text
    answer = answered.json()["messages"][1]
    assert answer["answer_kind"] == "image"
    assert captured[-1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert "base64" not in client.get(path, headers=headers).text
    report = path + f'/messages/{answer["id"]}/report'
    assert client.post(report, headers=headers, json={"reason": "Review the explanation."}).status_code == 204
    assert client.get("/api/admin/reports", headers=headers).status_code == 403
    flagged = client.get("/api/admin/reports", headers=staff).json()["items"][0]
    assert flagged["reason"] == "Review the explanation."
    assert client.patch("/api/admin/reports/" + flagged["id"], headers=staff, json={"resolved": True}).status_code == 200
    monkeypatch.setattr(voice, "speech_provider", lambda _: FIXTURE)
    monkeypatch.setattr(voice, "transcribe", lambda *_: ("What is osmosis?", []))
    assert client.post("/api/voice/transcribe?language=en", headers=headers,
                       files={"file": ("clip.wav", b"RIFF0000WAVEdata", "audio/wav")}).json()["text"] == "What is osmosis?"
    monkeypatch.setattr(voice, "speak", lambda *_: b"RIFF0000WAVEdata")
    assert client.post("/api/voice/speak", headers=headers, json={"text": "Water moves."}).headers["content-type"] == "audio/wav"
    assert speech.detect_audio(b"RIFF0000WAVEdata")[1] == "audio/wav"
    assert client.patch(f"/api/admin/users/{user_id}", headers=staff, json={"disabled": True}).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.patch("/api/admin/settings", headers=staff, json={"registration_open": False}).status_code == 200
    denied = client.post("/api/auth/register", json={"name": "New", "email": "new@example.com", "password": "a-test-study-password"})
    assert denied.status_code == 403


def test_account_delete_requires_password_and_queues_files(client, database, tmp_path, monkeypatch):
    from app.core.config import settings
    from app.services.account_cleanup import remove_next

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    owner, headers = account(client, "remove@example.com")
    with Session(database) as db:
        document = Document(owner_id=owner, filename="test.pdf", source_type="pdf", size_bytes=6)
        db.add(document); db.flush()
        target = source_path(document.id, "pdf"); target.write_bytes(b"%PDF-X")
        db.commit()
    assert client.request("DELETE", "/api/auth/me", headers=headers, json={"password": "wrong"}).status_code == 403
    assert client.request("DELETE", "/api/auth/me", headers=headers,
                          json={"password": "a-test-study-password"}).status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    with Session(database) as db:
        assert db.scalar(select(StorageDeletion)) is not None
        assert remove_next(db)
    assert not target.exists()
