from dataclasses import dataclass
from math import isfinite
import re

import httpx

from app.core.config import settings
from app.core.errors import AppError
from app.services.ai_providers import Provider, matching_chat_key, provider
from app.services.local_ai import piper_audio, speech_ready


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


def speech_provider(kind: str) -> Provider | None:
    if kind == "stt":
        name, model, url, key = settings.stt_provider, settings.stt_model, settings.stt_base_url, settings.stt_api_key
    else:
        name, model, url, key = settings.tts_provider, settings.tts_model, settings.tts_base_url, settings.tts_api_key
    if name == "local":
        return provider(name, model, "", "") if model == "piper" and speech_ready() else None
    token = key.get_secret_value() or matching_chat_key(name, url)
    return provider(name, model, url, token)


def detect_audio(header: bytes) -> tuple[str, str]:
    if header[:4] == b"RIFF" and header[8:12] == b"WAVE":
        return "recording.wav", "audio/wav"
    if header[:4] == bytes.fromhex("1a45dfa3"):
        return "recording.webm", "audio/webm"
    if header[4:8] == b"ftyp":
        return "recording.m4a", "audio/mp4"
    if header[:3] == b"ID3" or len(header) >= 2 and header[0] == 255 and header[1] & 224 == 224:
        return "recording.mp3", "audio/mpeg"
    raise AppError(415, "unsupported_audio", "Choose WebM, WAV, M4A, or MP3 audio.")


def is_audio(header: bytes, expected: str | None = None) -> bool:
    try:
        _, media_type = detect_audio(header)
    except AppError:
        return False
    return expected is None or media_type == expected


def _post(source: Provider, endpoint: str, **kwargs) -> httpx.Response:
    headers = {"Authorization": f"Bearer {source.api_key}"} if source.api_key else {}
    try:
        result = httpx.post(source.base_url + endpoint, headers=headers,
                            timeout=httpx.Timeout(70, connect=5), **kwargs)
    except httpx.TransportError as error:
        raise AppError(502, "speech_provider_unreachable", "The speech provider could not be reached. Try again.") from error
    if result.status_code in {401, 403}:
        raise AppError(503, "speech_credentials", "The speech provider rejected its credentials.")
    if not result.is_success:
        raise AppError(502, "speech_provider_failed", "The speech provider could not process this request.")
    return result


def transcribe(source: Provider, audio: bytes, language: str | None, *, timestamps: bool = False) -> tuple[str, list[Segment]]:
    filename, media_type = detect_audio(audio[:16])
    data = {"model": source.model, "response_format": "verbose_json" if timestamps else "json"}
    if language:
        data["language"] = language
    if timestamps:
        data["timestamp_granularities[]"] = "segment"
    result = _post(source, "/audio/transcriptions", data=data, files={"file": (filename, audio, media_type)})
    try:
        value = result.json()
        text = value["text"].strip()
        segments = [Segment(float(item["start"]), float(item["end"]), item["text"].strip())
                    for item in value.get("segments", []) if item["text"].strip()]
        if any(not isfinite(item.start) or not isfinite(item.end) or not 0 <= item.start < item.end for item in segments):
            raise ValueError("Invalid speech timestamps")
        if not text or timestamps and not segments:
            raise ValueError("No transcribed speech or timestamps")
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise AppError(422, "speech_not_available", "No usable speech was returned. Check the audio and the provider's timestamp support.") from error
    return text, segments


def speak(source: Provider, text: str, language: str | None = None) -> bytes:
    if source.name == "local":
        spoken = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", text)
        spoken = re.sub(r"(?m)^\s{0,3}[#>]+[ \t]*", "", spoken)
        spoken = spoken.replace("**", "").replace("`", "").strip()
        if not spoken:
            raise AppError(422, "no_spoken_text", "This answer has no text to read aloud.")
        audio = piper_audio(spoken, language)
    else:
        audio = _post(source, "/audio/speech", json={
            "model": source.model, "input": text, "voice": settings.tts_voice, "response_format": "wav",
        }).content
    if len(audio) <= 44 or not audio.startswith(b"RIFF") or audio[8:12] != b"WAVE":
        raise AppError(502, "invalid_speech_response", "The provider did not return WAV audio.")
    return audio
