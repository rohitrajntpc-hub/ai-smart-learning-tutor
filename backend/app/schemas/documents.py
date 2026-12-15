from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

DocumentStatus = Literal["queued", "processing", "ready", "failed"]


class DocumentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    status: DocumentStatus
    size_bytes: int
    page_count: int | None
    ocr_pages: int | None = None
    pages_without_text: int | None = None
    pages_to_review: list[int] | None = None
    error_message: str | None
    created_at: datetime


class DocumentList(BaseModel):
    items: list[DocumentView]
    page: int
    has_more: bool
    max_bytes: int


class PagePreview(BaseModel):
    page_number: int
    text: str
    truncated: bool
