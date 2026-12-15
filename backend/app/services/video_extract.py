import csv
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.core.errors import AppError
from app.services.speech import Segment, is_audio, speech_provider, transcribe

STAMP = r"(?:(\d{1,3}):)?(\d{2}):(\d{2})[.,](\d{3})"
CUE = re.compile(r"^\s*" + STAMP + r"\s+-->\s+" + STAMP)
MAX_CUES = 6000


def _seconds(groups) -> float:
    hours, minutes, seconds, fraction = groups
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds) + int(fraction) / 1000


def caption_segments(payload: str) -> list[Segment]:
    rows = payload.lstrip("\ufeff").splitlines()
    result = []
    for index, row in enumerate(rows):
        match = CUE.match(row)
        if not match:
            continue
        start, end = _seconds(match.groups()[:4]), _seconds(match.groups()[4:])
        text = []
        for line in rows[index + 1:]:
            if not line.strip() or CUE.match(line):
                break
            text.append(line)
        cleaned = " ".join(unescape(re.sub(r"<[^>]+>", "", " ".join(text))).split())
        if 0 <= start < end <= 86_400 and cleaned:
            result.append(Segment(start, end, cleaned))
        if len(result) > MAX_CUES:
            raise AppError(422, "captions_too_long", "Split this caption file into shorter sections.")
    if not result:
        raise AppError(422, "invalid_captions", "Choose WebVTT or SRT captions with valid timestamps.")
    return sorted(result, key=lambda item: item.start)


def youtube_captions(video_id: str) -> str:
    token = settings.youtube_captions_token.get_secret_value()
    if not token:
        raise AppError(422, "youtube_captions_required", "Attach authorized captions or matching original audio.")
    base = "https://www.googleapis.com/youtube/v3/captions"
    headers = {"Authorization": "Bearer " + token}
    try:
        listing = httpx.get(base, params={"part": "snippet", "videoId": video_id}, headers=headers, timeout=20)
        listing.raise_for_status()
        tracks = listing.json().get("items", [])
        if not tracks:
            raise ValueError("No tracks")
        track = sorted(tracks, key=lambda item: item.get("snippet", {}).get("language") not in {"en", "hi"})[0]
        response = httpx.get(base + "/" + quote(track["id"], safe=""), params={"tfmt": "vtt"}, headers=headers, timeout=20)
        response.raise_for_status()
        if len(response.content) > 2 * 1024 * 1024:
            raise ValueError("Caption file too large")
        return response.text
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        raise AppError(422, "youtube_captions_unavailable", "Authorized captions could not be downloaded. Attach captions or matching original audio.") from error


def _run(command: list[str], seconds: int) -> bytes:
    try:
        return subprocess.run(command, check=True, capture_output=True, timeout=seconds).stdout
    except FileNotFoundError as error:
        raise AppError(503, "ffmpeg_missing", "Install FFmpeg and ffprobe and check their paths in .env.") from error
    except subprocess.SubprocessError as error:
        raise AppError(422, "video_audio_unavailable", "The lecture audio could not be extracted. Check the file and its audio track.") from error


def lecture_duration(file: Path) -> float:
    duration = _run([settings.ffprobe_path, "-v", "error", "-protocol_whitelist", "file,pipe",
                     "-show_entries", "format=duration", "-of", "csv=p=0", str(file)], 15)
    try:
        seconds = float(duration.strip())
        if not 0 < seconds <= 900:
            raise ValueError()
        return seconds
    except ValueError as error:
        raise AppError(422, "lecture_duration", "Choose a readable lecture video up to 15 minutes.") from error


def lecture_segments(file: Path) -> list[Segment]:
    source = speech_provider("stt")
    if source is None:
        raise AppError(503, "transcription_not_configured", "Attach VTT or SRT captions, or configure speech-to-text.")
    lecture_duration(file)
    with TemporaryDirectory(prefix="lecture-", dir=file.parent) as directory:
        folder = Path(directory)
        manifest = folder / "segments.csv"
        _run([settings.ffmpeg_path, "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file,pipe", "-i", str(file),
              "-map", "0:a:0", "-vn", "-sn", "-dn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
              "-f", "segment", "-segment_time", "60", "-segment_list", str(manifest), "-segment_list_type", "csv",
              "-reset_timestamps", "1", str(folder / "clip-%02d.wav")], 100)
        with manifest.open(encoding="utf-8", newline="") as handle:
            clips = list(csv.reader(handle))

        precise = source.model in {"whisper-1", "whisper-large-v3", "whisper-large-v3-turbo"}

        def read_clip(item):
            name, start, end = item
            clip_start, clip_end = float(start), float(end)
            audio = (folder / Path(name).name).read_bytes()
            try:
                if precise:
                    _, segments = transcribe(source, audio, None, timestamps=True)
                    return [Segment(clip_start + segment.start, min(clip_end, clip_start + segment.end), segment.text)
                            for segment in segments if clip_start + segment.start < clip_end]
                text, _ = transcribe(source, audio, None)
                return [Segment(clip_start, clip_end, text)]
            except AppError as error:
                if error.code == "speech_not_available":
                    return []
                raise

        with ThreadPoolExecutor(max_workers=3) as workers:
            return [segment for clip in workers.map(read_clip, clips) for segment in clip]


def youtube_segments(file: Path, video_id: str) -> list[Segment]:
    if not file.exists():
        return caption_segments(youtube_captions(video_id))
    with file.open("rb") as source:
        audio = is_audio(source.read(16))
    if audio:
        return lecture_segments(file)
    return caption_segments(file.read_text(encoding="utf-8-sig"))


def extract(file: Path, source_type: str, video_id: str, captions: str | None = None) -> dict:
    if captions is not None:
        segments = caption_segments(captions)
        duration = lecture_duration(file)
        if any(item.start >= duration or item.end > duration + 0.25 for item in segments):
            raise AppError(422, "caption_timing", "Some captions fall outside the lecture. Check that the caption file matches this video.")
    else:
        segments = youtube_segments(file, video_id) if source_type == "youtube" else lecture_segments(file)
    if not segments:
        raise AppError(422, "no_speech", "There was no usable speech in the lecture.")
    if sum(len(item.text) for item in segments) > settings.max_pdf_text_chars:
        raise AppError(422, "transcript_too_long", "Split this lecture into shorter sections.")
    chunks = []
    step = settings.pdf_chunk_chars - settings.pdf_chunk_overlap
    for index, item in enumerate(segments, 1):
        for position, start in enumerate(range(0, len(item.text), step)):
            end = start + settings.pdf_chunk_chars
            chunks.append((index, position, item.text[start:end], item.start, item.end))
            if end >= len(item.text):
                break
    return {"page_count": len(segments), "chunks": chunks}


if __name__ == "__main__":
    try:
        captions = sys.stdin.buffer.read().decode("utf-8") if sys.argv[4:] == ["--captions-stdin"] else None
        result = extract(Path(sys.argv[1]), sys.argv[2], sys.argv[3], captions)
    except AppError as error:
        if error.code in {"speech_provider_unreachable", "speech_provider_failed"}:
            raise SystemExit(1) from error
        result = {"invalid": error.message}
    except UnicodeError:
        result = {"invalid": "Save the caption file as UTF-8 and upload it again."}
    print(json.dumps(result))
