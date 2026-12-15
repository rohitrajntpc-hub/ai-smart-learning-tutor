from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import UUID

import pymupdf
import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import ROOT, settings
from app.models.documents import Document, DocumentChunk, IngestionJob
from app.services.documents import pdf_path
from app.services.ingestion import claim_next, finish, process_claim

PDF_WORDS = ["Osmosis moves water through a membrane.", "A cell membrane controls entry and exit."]


@pytest.fixture
def storage(tmp_path, monkeypatch):
    storage_dir = tmp_path / "pdfs"
    monkeypatch.setattr(settings, "storage_dir", storage_dir)
    return storage_dir


def build_pdf(lines, **options):
    with pymupdf.open() as pdf:
        for line in lines:
            page = pdf.new_page()
            if line:
                page.insert_text((72, 72), line)
        return pdf.tobytes(**options)


def account(client, email="reader@example.com"):
    response = client.post("/api/auth/register", json={
        "name": "PDF Reader", "email": email, "password": "a-good-study-password",
    })
    assert response.status_code == 201
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def upload(client, headers, pdf=None, filename="Cell biology.pdf", media="application/pdf"):
    if pdf is None:
        pdf = build_pdf(PDF_WORDS)
    return client.post("/api/documents/upload", headers=headers,
                       files={"file": (filename, BytesIO(pdf), media)})


def work(database):
    with Session(database) as db:
        claim = claim_next(db)
        assert claim is not None
        process_claim(db, claim)


def test_upload_process_preview_and_download(client, database, storage):
    headers = account(client)
    pdf = build_pdf(PDF_WORDS)
    response = upload(client, headers, pdf)
    assert response.status_code == 202
    data = response.json()
    key = data["id"]
    path = f"/api/documents/{key}"
    assert data["status"] == "queued"
    assert data["page_count"] is None
    assert pdf_path(UUID(key)).read_bytes() == pdf
    assert client.get(path + "/pages/1", headers=headers).status_code == 409
    work(database)
    status = client.get(path + "/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["status"] == "ready"
    assert status.json()["page_count"] == 2
    for page, line in enumerate(PDF_WORDS, start=1):
        preview = client.get(path + f"/pages/{page}", headers=headers)
        assert preview.json() == {"page_number": page, "text": line, "truncated": False}
    assert client.get(path + "/pages/3", headers=headers).status_code == 404
    download = client.get(path + "/file", headers=headers)
    assert download.content == pdf
    assert download.headers["content-disposition"].startswith("attachment")
    assert download.headers["cache-control"] == "no-store"
    assert client.get("/api/documents?search=cell", headers=headers).json()["items"][0]["id"] == key
    assert client.get("/api/documents?search=other", headers=headers).json()["items"] == []
    with Session(database) as db:
        assert db.scalar(select(IngestionJob.document_id)) is None
        assert db.scalars(select(DocumentChunk.page_number).order_by(DocumentChunk.page_number)).all() == [1, 2]


def test_document_owner_isolation_and_deletion(client, database, storage):
    owner = account(client)
    unrelated = account(client, "another-reader@example.com")
    key = upload(client, owner).json()["id"]
    target = pdf_path(UUID(key))
    work(database)
    path = f"/api/documents/{key}"
    assert client.get("/api/documents", headers=unrelated).json()["items"] == []
    for endpoint in ("", "/status", "/file", "/pages/1"):
        assert client.get(path + endpoint, headers=unrelated).status_code == 404
    assert client.delete(path, headers=unrelated).status_code == 404
    assert client.delete(path, headers=owner).status_code == 204
    assert client.get(path, headers=owner).status_code == 404
    work(database)
    assert not target.exists()
    with Session(database) as db:
        assert db.scalar(select(Document.id)) is None
        assert db.scalar(select(DocumentChunk.id)) is None
        assert db.scalar(select(IngestionJob.document_id)) is None


def test_reject_invalid_and_oversized_uploads(client, storage, monkeypatch):
    headers = account(client)
    assert upload(client, headers, b"hello", "notes.txt", "text/plain").status_code == 415
    assert upload(client, headers, b"hello", "notes.pdf").status_code == 415
    assert upload(client, headers, b"%PDF-", "notes.pdf", "text/plain").status_code == 415
    monkeypatch.setattr(settings, "max_pdf_mb", 1)
    for extra in (1, 20_000):
        oversized_pdf = b"%PDF-" + bytes(settings.max_pdf_bytes - 5 + extra)
        failure = upload(client, headers, oversized_pdf)
        assert failure.status_code == 413
        assert failure.json()["error"]["code"] == "pdf_too_large"
    assert client.get("/api/documents", headers=headers).json()["items"] == []
    assert not storage.exists()


@pytest.mark.parametrize(("kind", "message"), [
    ("broken", "damaged"),
    ("scanned", "No readable text"),
    ("locked", "password-protected"),
])
def test_extraction_errors_become_visible(client, database, storage, kind, message):
    headers = account(client)
    if kind == "broken":
        pdf = b"%PDF-1.7\nthis is not a valid PDF"
    elif kind == "scanned":
        pdf = build_pdf([""])
    else:
        pdf = build_pdf(PDF_WORDS, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                        user_pw="private-pdf-password", owner_pw="pdf-owner-password")
    key = upload(client, headers, pdf).json()["id"]
    work(database)
    status = client.get(f"/api/documents/{key}/status", headers=headers).json()
    assert status["status"] == "failed"
    assert message in status["error_message"]


@pytest.mark.skipif(not (ROOT / settings.ocr_tessdata_dir / "eng.traineddata").is_file(), reason="Install OCR language data.")
def test_image_pdf_is_searchable_and_reports_page_coverage(client, database, storage):
    headers = account(client)
    with pymupdf.open(stream=build_pdf(["MEMBRANE TRANSPORT"]), filetype="pdf") as text_pdf:
        image = text_pdf[0].get_pixmap(matrix=pymupdf.Matrix(3, 3))
        with pymupdf.open() as scan:
            page = scan.new_page()
            page.insert_image(page.rect, pixmap=image)
            scan.new_page()
            payload = scan.tobytes()
    key = upload(client, headers, payload, "Scanned lecture.pdf").json()["id"]
    work(database)
    response = client.get(f"/api/documents/{key}", headers=headers).json()
    assert response["status"] == "ready", response
    assert response["page_count"] == 2
    assert response["ocr_pages"] == response["pages_without_text"] == 1
    assert response["pages_to_review"] == [2]
    assert "MEMBRANE TRANSPORT" in client.get(f"/api/documents/{key}/pages/1", headers=headers).json()["text"]
    assert client.get(f"/api/documents/{key}/pages/2", headers=headers).json()["text"] == ""


def test_expired_lease_and_deleted_document_cannot_publish(client, database, storage):
    headers = account(client)
    key = upload(client, headers).json()["id"]
    with Session(database) as db:
        stale = claim_next(db)
        assert stale is not None
        assert claim_next(db) is None
        db.execute(update(IngestionJob).values(available_at=datetime.now(UTC) - timedelta(seconds=1)))
        db.commit()
        replacement = claim_next(db)
        assert replacement is not None and replacement.lease_id != stale.lease_id
        finish(db, stale, {"page_count": 1, "chunks": [[1, 0, "old job"]]})
    assert client.delete(f"/api/documents/{key}", headers=headers).status_code == 204
    with Session(database) as db:
        finish(db, replacement, {"page_count": 1, "chunks": [[1, 0, "old job"]]})
        assert db.scalar(select(DocumentChunk.id)) is None
    work(database)
    assert not pdf_path(UUID(key)).exists()
