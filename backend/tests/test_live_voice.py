import pytest
from starlette.websockets import WebSocketDisconnect

from app.api.routes import live_voice
from app.services.ai_providers import Provider

ORIGIN = {"origin": "http://localhost:5173"}


def token(client):
    result = client.post("/api/auth/register", json={
        "email": "ann@example.com", "name": "Ann Student", "password": "secure-correct-horse-password",
    })
    assert result.status_code == 201
    return result.json()["access_token"]


def test_live_voice_checks_origin_token_and_frame_limits(client, database, monkeypatch):
    monkeypatch.setattr(live_voice, "engine", database)
    source = Provider("openai-compatible", "fixture", "http://127.0.0.1:1/v1", "")
    monkeypatch.setattr(live_voice, "chat_provider", lambda: source)
    monkeypatch.setattr(live_voice, "speech_provider", lambda name: source)
    with pytest.raises(WebSocketDisconnect) as denied:
        with client.websocket_connect("/ws/voice", headers={"origin": "https://elsewhere.example"}):
            pass
    assert denied.value.code == 1008

    with client.websocket_connect("/ws/voice", headers=ORIGIN) as socket:
        socket.send_json({"token": "invalid"})
        assert socket.receive_json()["type"] == "error"
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()

    access = token(client)
    with client.websocket_connect("/ws/voice", headers=ORIGIN) as socket:
        socket.send_json({"token": access})
        assert socket.receive_json() == {"type": "ready", "server_audio": True}
        socket.send_bytes(b"a" * (live_voice.MAX_FRAME + 1))
        assert socket.receive_json()["message"] == "The recording is too large. Try a shorter question."

