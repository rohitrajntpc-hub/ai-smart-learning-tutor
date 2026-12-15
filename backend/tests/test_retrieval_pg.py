import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.auth import User
from app.models.documents import Document, DocumentChunk
from app.services.ai_providers import EmbeddingSpec, Provider
from app.services.retrieval import relevant_chunks


def test_cosine_search_ranks_pages_and_scopes_documents(monkeypatch):
    url = os.environ.get("TUTOR_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TUTOR_TEST_DATABASE_URL to an isolated migrated PostgreSQL database with pgvector.")
    monkeypatch.setattr(settings, "rag_top_k", 2)
    monkeypatch.setattr(settings, "rag_min_similarity", 0.75)
    spec = EmbeddingSpec(Provider("openai-compatible", "retrieval-test", "http://127.0.0.1:1", ""), 3)
    engine = create_engine(url, connect_args={"prepare_threshold": None})
    try:
        with Session(engine) as db:
            suffix = uuid4().hex
            owner = User(email=f"owner-{suffix}@example.com", password_hash="fixture")
            outsider = User(email=f"outsider-{suffix}@example.com", password_hash="fixture")
            db.add_all([owner, outsider])
            db.flush()

            def document(user, key, name, state="ready"):
                item = Document(owner_id=user.id, filename=name, status=state, size_bytes=10, page_count=2, embedding_key=key)
                db.add(item)
                db.flush()
                return item

            own = document(owner, spec.key, "Biology notes.pdf")
            other = document(outsider, spec.key, "Another student's notes.pdf")
            obsolete = document(owner, "old-embedding-provider", "Old notes.pdf")
            deleting = document(owner, spec.key, "Deleted notes.pdf", state="deleting")
            alternate = document(owner, spec.key, "Class review.pdf")

            def chunk(item, page, position, content, vector):
                db.add(DocumentChunk(document_id=item.id, page_number=page, position=position, content=content, embedding=vector))

            chunk(own, 1, 0, "Photosynthesis captures light.", [0, 1, 0])
            for index in range(40):
                chunk(own, 2, index, "Osmosis moves water through a selective membrane.", [1, 0, 0])
            chunk(other, 2, 0, "Private osmosis notes.", [1, 0, 0])
            chunk(obsolete, 2, 0, "An obsolete vector from a different model.", [1, 0, 0, 0])
            chunk(deleting, 2, 0, "Deleted osmosis notes.", [1, 0, 0])
            chunk(alternate, 1, 0, "An example of osmosis in plants.", [0.9, 0.1, 0])
            db.flush()

            def pages(vector, selected):
                return [(item.citation.document_id, item.citation.page_number)
                        for item in relevant_chunks(db, owner.id, spec, vector, selected).values()]

            expected = {(own.id, 2), (alternate.id, 1)}
            ranked = pages([1, 0, 0], [])
            relevant = set(ranked) & expected
            assert len(relevant) / len(ranked) == 1.0  # Precision at 2 on the labeled fixture.
            assert len(relevant) / len(expected) == 1.0  # Recall at 2 on the labeled fixture.
            assert ranked == [(own.id, 2), (alternate.id, 1)]
            assert pages([1, 0, 0], [own.id]) == [(own.id, 2)]
            assert pages([1, 0, 0], [other.id]) == []
            assert pages([0, 1, 0], []) == [(own.id, 1)]
            assert pages([0, 0, 1], [own.id]) == []
    finally:
        engine.dispose()
