from contextlib import asynccontextmanager

from fastapi import Request
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException

from app.core.errors import AppError


@asynccontextmanager
async def bounded_form(request: Request, limit: int, *, fields: int = 0, files: int = 1):
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "multipart/form-data":
        raise AppError(415, "upload_type", "Send a multipart upload.")
    received = 0
    capacity = limit + 32_768

    async def receive():
        nonlocal received
        message = await request.receive()
        received += len(message.get("body", b""))
        if received > capacity:
            raise MultiPartException("Upload too large")
        return message

    upload = Request(request.scope, receive=receive)
    try:
        async with upload.form(max_files=files, max_fields=fields, max_part_size=16_384) as form:
            yield form
    except (HTTPException, MultiPartException) as error:
        if received > capacity:
            raise AppError(413, "upload_too_large", f"Choose a file up to {limit // (1024 * 1024)} MB.") from error
        raise AppError(400, "invalid_upload", "This upload could not be read.") from error


def form_file(form, limit: int, *, field: str = "file") -> UploadFile:
    file = form.get(field)
    if not isinstance(file, UploadFile) or not file.size:
        raise AppError(422, "file_required", "Choose a file to upload.")
    if file.size > limit:
        raise AppError(413, "upload_too_large", f"Choose a file up to {limit // (1024 * 1024)} MB.")
    return file
