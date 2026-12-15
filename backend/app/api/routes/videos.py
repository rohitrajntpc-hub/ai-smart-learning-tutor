from typing import Annotated
import re
import shutil
from datetime import UTC, datetime
from pathlib import PurePath
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from jwt import InvalidTokenError
from starlette.background import BackgroundTask
from pydantic import BaseModel
from sqlalchemy import select

from app.api.dependencies import CurrentUser, Db, authenticated_user, bearer, check_origin
from app.api.uploads import bounded_form, form_file
from app.core.config import settings
from app.core.errors import AppError
from app.core.rate_limit import rate_limit
from app.core.security import VIDEO_GRANT_SECONDS, read_access_token, read_video_grant, video_grant
from app.models.documents import Document, DocumentChunk, IngestionJob
from app.schemas.documents import DocumentView
from app.services.file_store import drop_local_copy, open_source, publish, remove_source
from app.services.documents import document_view, queue_deletion, source_path
from app.services.speech import is_audio, speech_provider
from app.services.auth import active_user


class VideoView(DocumentView):
    source_type: str
    youtube_id: str | None


router = APIRouter(prefix="/api/videos", tags=["Video learning"], dependencies=[Depends(check_origin)])
PLAYBACK_COOKIE = "tutor_media"
CAPTIONS_MAX = 2 * 1024 * 1024
AUDIO_TYPES = {".wav": "audio/wav", ".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".webm": "audio/webm"}


def youtube_id(url: str) -> str:
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        parts = parsed.path.strip("/").split("/")
        value = ""
        if parsed.scheme == "https" and host == "youtu.be":
            value = parts[0]
        elif parsed.scheme == "https" and host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            value = parse_qs(parsed.query).get("v", [""])[0] if parts == ["watch"] else (
                parts[1] if len(parts) == 2 and parts[0] in {"shorts", "embed", "live"} else "")
        if re.fullmatch(r"[\w-]{11}", value, flags=re.ASCII) and not parsed.username and not parsed.password:
            return value
    except ValueError:
        pass
    raise AppError(422, "invalid_youtube_url", "Enter an HTTPS YouTube video link.")


def create(db, owner, title, kind, *, upload=None, external=None, captions=None):
    uid = uuid4()
    file = source_path(uid, kind)
    staged = file.with_suffix(".part")
    saved = False
    try:
        if upload:
            file.parent.mkdir(parents=True, exist_ok=True)
            with staged.open("xb") as output:
                shutil.copyfileobj(upload.file, output, length=256 * 1024)
            staged.replace(file)
            publish(file)
        document = Document(id=uid, owner_id=owner, filename=title, source_type=kind, youtube_id=external,
                            size_bytes=upload.size if upload else 0)
        db.add(document)
        db.flush()
        db.add(IngestionJob(document_id=uid, available_at=datetime.now(UTC), captions_text=captions))
        result = VideoView.model_validate(document)
        db.commit()
        saved = True
        drop_local_copy(file)
        return result
    except OSError as error:
        raise AppError(503, "video_storage_unavailable", "The video could not be saved.") from error
    finally:
        if not saved:
            for item in (staged, file):
                try:
                    if item == file:
                        remove_source(item)
                    else:
                        item.unlink(missing_ok=True)
                except OSError:
                    pass


async def read_lecture_captions(form) -> str:
    upload = form_file(form, CAPTIONS_MAX, field="captions")
    if PurePath(upload.filename or "").suffix.lower() not in {".vtt", ".srt"}:
        raise AppError(415, "caption_type", "Choose a WebVTT (.vtt) or SubRip (.srt) caption file.")
    try:
        captions = (await upload.read()).decode("utf-8-sig")
        if "\x00" in captions:
            raise ValueError("NUL in caption file")
    except ValueError as error:
        raise AppError(422, "caption_encoding", "Save the caption file as UTF-8 and upload it again.") from error
    return captions


@router.post("/upload", status_code=202, dependencies=[Depends(rate_limit("video_upload", 12, 600))])
async def upload(request: Request, db: Db, user: CurrentUser) -> VideoView:
    limit = settings.max_video_mb * 1024 * 1024
    async with bounded_form(request, limit + CAPTIONS_MAX, files=2) as form:
        video = form_file(form, limit)
        title = PurePath((video.filename or "").replace("\\", "/")).name
        header = await video.read(16)
        await video.seek(0)
        suffix = PurePath(title).suffix.lower()
        matches = (suffix in {".mp4", ".mov", ".m4v"} and header[4:8] == b"ftyp"
                   or suffix == ".webm" and header.startswith(bytes.fromhex("1a45dfa3")))
        if not matches:
            raise AppError(415, "invalid_video_type", "Choose an MP4, MOV, M4V, or WebM lecture video.")
        captions = await read_lecture_captions(form) if "captions" in form else None
        if captions is None and speech_provider("stt") is None:
            raise AppError(422, "lecture_captions_required", "Attach a VTT or SRT caption file to study this lecture.")
        return await run_in_threadpool(create, db, user.id, title[:240], "video", upload=video, captions=captions)


@router.post("/youtube", status_code=202, dependencies=[Depends(rate_limit("youtube_upload", 12, 600))])
async def youtube(request: Request, db: Db, user: CurrentUser) -> VideoView:
    limit = settings.max_video_mb * 1024 * 1024
    async with bounded_form(request, limit, fields=2) as form:
        link, title = str(form.get("url", "")), str(form.get("title", "")).strip()
        external = youtube_id(link)
        source = form_file(form, limit) if "file" in form else None
        if source is None:
            if user.role != "admin" or not settings.youtube_captions_token.get_secret_value():
                raise AppError(422, "captions_required", "Attach authorized captions or matching original audio for this YouTube video.")
        else:
            suffix = PurePath(source.filename or "").suffix.lower()
            header = await source.read(16)
            await source.seek(0)
            if suffix in {".vtt", ".srt"}:
                if source.size > CAPTIONS_MAX:
                    raise AppError(413, "captions_too_large", "Choose a caption file up to 2 MB.")
                if is_audio(header):
                    raise AppError(415, "caption_type", "Attach audio using its original file extension.")
            elif suffix not in AUDIO_TYPES or not is_audio(header, AUDIO_TYPES[suffix]):
                raise AppError(415, "youtube_source_type", "Choose VTT or SRT captions, or WAV, M4A, MP3, or WebM audio.")
            elif speech_provider("stt") is None:
                raise AppError(422, "youtube_audio_unavailable", "Automatic transcription is unavailable. Attach VTT or SRT captions.")
        return await run_in_threadpool(create, db, user.id, title[:240] or "YouTube " + external,
                                       "youtube", external=external, upload=source)


def owned_video(db, owner, video_id):
    document = document_view(db, owner, video_id)
    if document.source_type == "pdf":
        raise AppError(404, "video_not_found", "That video is unavailable.")
    return document


@router.get("")
def index(db: Db, user: CurrentUser, page: int = Query(1, ge=1, le=2000)):
    items = list(db.scalars(select(Document).where(Document.owner_id == user.id, Document.source_type != "pdf",
                                                 Document.status != "deleting")
                           .order_by(Document.created_at.desc(), Document.id).offset((page - 1) * 12).limit(13)))
    return {"items": [VideoView.model_validate(item) for item in items[:12]],
            "has_more": len(items) > 12, "max_mb": settings.max_video_mb,
            "transcription_available": speech_provider("stt") is not None}


@router.get("/{video_id}")
@router.get("/{video_id}/status")
def detail(video_id: UUID, db: Db, user: CurrentUser) -> VideoView:
    return VideoView.model_validate(owned_video(db, user.id, video_id))


def queue_captions(db, owner: UUID, video_id: UUID, captions: str) -> VideoView:
    item = db.scalar(select(Document).where(
        Document.id == video_id, Document.owner_id == owner, Document.source_type == "video", Document.status != "deleting",
    ).with_for_update())
    if item is None:
        raise AppError(404, "video_not_found", "That video is unavailable.")
    if item.status != "failed":
        raise AppError(409, "video_captions_unavailable", "Add replacement captions when a lecture has failed processing.")
    item.status = "queued"
    item.error_message = None
    db.add(IngestionJob(document_id=video_id, available_at=datetime.now(UTC), captions_text=captions))
    result = VideoView.model_validate(item)
    db.commit()
    return result


@router.post("/{video_id}/captions", status_code=202, dependencies=[Depends(rate_limit("video_upload", 12, 600))])
async def retry_with_captions(video_id: UUID, request: Request, db: Db, user: CurrentUser) -> VideoView:
    async with bounded_form(request, CAPTIONS_MAX) as form:
        captions = await read_lecture_captions(form)
    return await run_in_threadpool(queue_captions, db, user.id, video_id, captions)


@router.get("/{video_id}/transcript")
def transcript(video_id: UUID, db: Db, user: CurrentUser, page: int = Query(1, ge=1, le=2000)):
    item = owned_video(db, user.id, video_id)
    if item.status != "ready":
        raise AppError(409, "video_processing", "Wait for the video to finish processing.")
    rows = db.execute(select(DocumentChunk.start_seconds, DocumentChunk.end_seconds, DocumentChunk.content)
                      .where(DocumentChunk.document_id == video_id, DocumentChunk.position == 0)
                      .order_by(DocumentChunk.page_number).offset((page - 1) * 30).limit(31)).all()
    return {"items": [{"start": a, "end": b, "text": c} for a, b, c in rows[:30]], "has_more": len(rows) > 30}


@router.post("/{video_id}/playback", status_code=204)
def prepare_playback(video_id: UUID, request: Request, db: Db,
                     credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> Response:
    if credentials is None:
        raise AppError(401, "session_expired", "Please sign in again.")
    try:
        user_id, session_id = read_access_token(credentials.credentials)
    except (InvalidTokenError, ValueError, TypeError) as error:
        raise AppError(401, "session_expired", "Please sign in again.") from error
    user = active_user(db, user_id, session_id)
    item = owned_video(db, user.id, video_id)
    if item.source_type != "video":
        raise AppError(404, "video_file_not_found", "The uploaded lecture file is unavailable.")
    reply = Response(status_code=204, headers={"Cache-Control": "no-store"})
    reply.set_cookie(PLAYBACK_COOKIE, video_grant(user.id, session_id, video_id), max_age=VIDEO_GRANT_SECONDS,
                     path=request.url.path.removesuffix("/playback") + "/file", httponly=True,
                     secure=settings.cookie_secure, samesite="lax")
    return reply


def requested_range(header: str, size: int) -> tuple[int, int] | None:
    match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", header.strip(), flags=re.ASCII | re.IGNORECASE)
    if not match or size <= 0:
        return None
    first, last = match.groups()
    if not first:
        if not last or int(last) == 0:
            return None
        return max(0, size - int(last)), size - 1
    start = int(first)
    end = min(size - 1, int(last)) if last else size - 1
    return (start, end) if start <= end else None


def read_bytes(stream, length: int):
    remaining = length
    try:
        while remaining:
            data = stream.read(min(256 * 1024, remaining))
            if not data:
                break
            yield data
            remaining -= len(data)
    finally:
        stream.close()


@router.get("/{video_id}/file")
@router.head("/{video_id}/file")
def file(video_id: UUID, request: Request, db: Db,
         credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials:
        user = authenticated_user(db, credentials)
    else:
        try:
            user_id, session_id = read_video_grant(request.cookies.get(PLAYBACK_COOKIE, ""), video_id)
        except (InvalidTokenError, ValueError, TypeError) as error:
            raise AppError(401, "video_playback_expired", "Open the video player again to continue.") from error
        user = active_user(db, user_id, session_id)
    item = owned_video(db, user.id, video_id)
    if item.source_type != "video":
        raise AppError(404, "video_file_not_found", "The uploaded lecture file is unavailable.")
    content_type = "video/webm" if item.filename.lower().endswith(".webm") else "video/mp4"
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "private, no-store"}
    range_header = request.headers.get("range")
    bounds = requested_range(range_header, item.size_bytes) if range_header is not None else None
    if range_header is not None and bounds is None:
        return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{item.size_bytes}"})
    start, end = bounds or (0, item.size_bytes - 1)
    length = end - start + 1
    headers["Content-Length"] = str(length)
    if bounds:
        headers["Content-Range"] = f"bytes {start}-{end}/{item.size_bytes}"
    try:
        stream = open_source(source_path(item.id, item.source_type), bounds)
    except FileNotFoundError as error:
        raise AppError(404, "video_file_not_found", "The uploaded lecture file is unavailable.") from error
    except OSError as error:
        raise AppError(503, "video_storage_unavailable", "The source storage is temporarily unavailable.") from error
    status = 206 if bounds else 200
    if request.method == "HEAD":
        stream.close()
        return Response(status_code=status, headers=headers, media_type=content_type)
    return StreamingResponse(read_bytes(stream, length), status_code=status, headers=headers, media_type=content_type,
                             background=BackgroundTask(stream.close))


@router.delete("/{video_id}", status_code=204)
def delete(video_id: UUID, db: Db, user: CurrentUser) -> Response:
    owned_video(db, user.id, video_id)
    queue_deletion(db, user.id, video_id)
    return Response(status_code=204)
