from time import monotonic
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, StringConstraints

from app.api.dependencies import CurrentUser, Db, check_origin
from app.api.uploads import bounded_form, form_file
from app.core.errors import AppError
from app.core.rate_limit import rate_limit
from app.services.ai_usage import record
from app.services.speech import speak, speech_provider, transcribe

router = APIRouter(prefix="/api/voice", tags=["Voice tutor"], dependencies=[Depends(check_origin)])
MAX_AUDIO = 12 * 1024 * 1024


class SpeakRequest(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    language: Literal["en", "hi"] | None = None


@router.get("/status")
def readiness(user: CurrentUser):
    return {"transcription": speech_provider("stt") is not None, "speech": speech_provider("tts") is not None}


@router.post("/transcribe", dependencies=[Depends(rate_limit("voice_transcribe", 20, 600))])
async def upload(request: Request, db: Db, user: CurrentUser, language: Literal["en", "hi"] | None = None):
    source = speech_provider("stt")
    if not source:
        raise AppError(503, "transcription_not_configured", "Configure a speech-to-text provider in .env.")
    async with bounded_form(request, MAX_AUDIO) as form:
        audio = await form_file(form, MAX_AUDIO).read()
    def execute():
        db.rollback()
        started = monotonic()
        try:
            text, _ = transcribe(source, audio, language)
        except AppError as error:
            record(db, user.id, "voice_transcribe", source, started, error.code)
            raise
        record(db, user.id, "voice_transcribe", source, started)
        return {"text": text}
    return await run_in_threadpool(execute)


@router.post("/speak", dependencies=[Depends(rate_limit("voice_speak", 30, 600))])
def speech(data: SpeakRequest, db: Db, user: CurrentUser):
    source = speech_provider("tts")
    if not source:
        raise AppError(503, "speech_not_configured", "Configure a text-to-speech provider in .env.")
    db.rollback()
    started = monotonic()
    try:
        audio = speak(source, data.text, data.language)
    except AppError as error:
        record(db, user.id, "voice_speak", source, started, error.code)
        raise
    record(db, user.id, "voice_speak", source, started)
    return Response(audio, media_type="audio/wav")
