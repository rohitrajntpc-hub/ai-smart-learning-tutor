import asyncio
import re
from time import monotonic
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from jwt import InvalidTokenError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.routes.voice import MAX_AUDIO
from app.core.config import settings
from app.core.errors import AppError
from app.core.rate_limit import rate_limit
from app.core.security import read_access_token
from app.db.session import engine
from app.schemas.chat import SendQuestion
from app.services import chat
from app.services.ai_providers import chat_provider
from app.services.ai_usage import record
from app.services.auth import active_user
from app.services.speech import speak, speech_provider, transcribe

router = APIRouter()
limit_connections = rate_limit("live_voice_connect", 40, 600)
MAX_FRAME = 512 * 1024


class Start(BaseModel):
    token: str = Field(min_length=1, max_length=2000)
    language: Literal["en", "hi"] = "en"
    session_id: UUID | None = None


def check_session(user_id, session_id):
    with Session(engine) as db:
        active_user(db, user_id, session_id)


async def start_turn(socket: WebSocket):
    frame = await asyncio.wait_for(socket.receive(), timeout=8)
    if frame["type"] == "websocket.disconnect":
        raise WebSocketDisconnect()
    first = frame.get("text")
    if first is None or len(first) > 4096:
        raise ValueError("Invalid voice message")
    options = Start.model_validate_json(first)
    user_id, login_id = read_access_token(options.token)
    await run_in_threadpool(check_session, user_id, login_id)
    return user_id, login_id, options


async def read_audio(socket: WebSocket) -> bytes:
    audio = bytearray()
    async with asyncio.timeout(100):
        while True:
            frame = await socket.receive()
            if frame["type"] == "websocket.disconnect":
                raise WebSocketDisconnect()
            if frame.get("text") == "finish":
                if not audio:
                    raise AppError(422, "empty_voice_turn", "Record a question before sending it.")
                return bytes(audio)
            chunk = frame.get("bytes")
            if chunk is None:
                raise AppError(422, "invalid_voice_frame", "The recording was interrupted. Try again.")
            if len(chunk) > MAX_FRAME or len(audio) + len(chunk) > MAX_AUDIO:
                raise AppError(413, "voice_turn_too_large", "The recording is too large. Try a shorter question.")
            audio.extend(chunk)


def call_speech(user_id, operation, source, call):
    started = monotonic()
    with Session(engine) as db:
        try:
            result = call()
        except AppError as error:
            record(db, user_id, operation, source, started, error.code)
            raise
        record(db, user_id, operation, source, started)
        return result


def answer(user_id, login_id, options, text):
    with Session(engine) as db:
        active_user(db, user_id, login_id)
        session_id = options.session_id or chat.create_session(db, user_id, chat.DEFAULT_TITLE).id
        return chat.answer_question(db, user_id, session_id, SendQuestion(
            text=text, language=options.language, length="short",
        ))


def spoken_groups(text: str):
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", clean)
    words = re.sub(r"[*#_`]", "", clean).split()
    group = []
    size = 0
    for word in words:
        group.append(word)
        size += len(word) + 1
        if size >= 160 and (word.endswith((".", "!", "?", "।")) or size >= 360):
            yield " ".join(group)
            group.clear()
            size = 0
    if group:
        yield " ".join(group)


async def deliver(socket, user_id, login_id, options, audio, stt, tts):
    transcript, _ = await run_in_threadpool(
        call_speech, user_id, "live_transcribe", stt, lambda: transcribe(stt, audio, options.language),
    )
    transcript = transcript.strip()[:4000]
    await socket.send_json({"type": "transcript", "text": transcript})
    turn = await run_in_threadpool(answer, user_id, login_id, options, transcript)
    message = turn.messages[-1]
    await socket.send_json({"type": "answer", "session_id": str(turn.session.id), "message": message.model_dump(mode="json")})
    if tts:
        for text in spoken_groups(message.text[:4000]):
            audio = await run_in_threadpool(call_speech, user_id, "live_speak", tts, lambda: speak(tts, text, options.language))
            await socket.send_bytes(audio)
    await socket.send_json({"type": "done"})


@router.websocket("/ws/voice")
async def live_voice(socket: WebSocket):
    if socket.headers.get("origin") not in settings.allowed_origins:
        await socket.close(code=1008)
        return
    await socket.accept()
    try:
        limit_connections(socket)
        user_id, login_id, options = await start_turn(socket)
        stt, tts = speech_provider("stt"), speech_provider("tts")
        if stt is None or chat_provider() is None:
            raise AppError(503, "live_voice_unavailable", "Live voice needs a chat and transcription provider.")
        await socket.send_json({"type": "ready", "server_audio": tts is not None})
        audio = await read_audio(socket)
        # Check for a closed browser while providers generate the response.
        work = asyncio.create_task(deliver(socket, user_id, login_id, options, audio, stt, tts))
        disconnected = asyncio.create_task(socket.receive())
        try:
            done, _ = await asyncio.wait({work, disconnected}, return_when=asyncio.FIRST_COMPLETED)
            if work in done:
                work.result()
        finally:
            for task in (work, disconnected):
                if not task.done():
                    task.cancel()
            await asyncio.gather(work, disconnected, return_exceptions=True)
        if disconnected not in done:
            await socket.close()
    except WebSocketDisconnect:
        return
    except (AppError, InvalidTokenError, ValueError, TypeError, TimeoutError) as error:
        message = error.message if isinstance(error, AppError) else "The voice connection expired or received invalid data. Try again."
        await socket.send_json({"type": "error", "message": message})
        await socket.close(code=1008)

