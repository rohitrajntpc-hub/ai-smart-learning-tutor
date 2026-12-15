"""Opt-in end-to-end grounding smoke test against the configured AI providers."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session

from app.models.auth import User
from app.models.documents import Document, DocumentChunk
from app.schemas.chat import SendQuestion
from app.services import chat
from app.services.ai_providers import chat_provider, embed, embedding_spec


@pytest.mark.skipif(os.getenv("TUTOR_TEST_LIVE_AI") != "1", reason="Opt in to calls to configured AI providers.")
def test_bilingual_grounding_with_configured_providers():
    url = os.getenv("TUTOR_TEST_DATABASE_URL")
    assert url, "Set TUTOR_TEST_DATABASE_URL to an isolated migrated PostgreSQL database."
    spec = embedding_spec()
    assert spec and chat_provider(), "Enable chat and embedding providers in the test environment."

    records = [
        ("Osmosis.pdf", "pdf", "Osmosis is the movement of water across a selectively permeable membrane.", 2, None, None),
        ("परासरण lecture", "video", "परासरण में पानी एक अर्धपारगम्य झिल्ली से होकर जाता है।", 1, 12.0, 19.0),
        ("Orbits.pdf", "pdf", "Gravity is the attractive force that keeps planets in orbit around the Sun.", 3, None, None),
    ]
    vectors = embed(spec, [record[2] for record in records])
    owner_id = uuid4()
    engine = create_engine(url, connect_args={"prepare_threshold": None})
    try:
        with Session(engine) as db:
            db.add(User(id=owner_id, email=f"provider-eval-{owner_id.hex}@example.com", password_hash="fixture"))
            documents = []
            for (name, kind, text, page, start, end), vector in zip(records, vectors, strict=True):
                doc_id = uuid4()
                documents.append(doc_id)
                db.add(Document(id=doc_id, owner_id=owner_id, filename=name, source_type=kind,
                                size_bytes=1, status="ready", page_count=page, embedding_key=spec.key))
                db.flush()
                db.add(DocumentChunk(document_id=doc_id, page_number=page, position=0, content=text,
                                     embedding=vector, start_seconds=start, end_seconds=end))
            db.commit()

            def ask(text, language, doc_id=None):
                session = chat.create_session(db, owner_id, chat.DEFAULT_TITLE)
                return chat.answer_question(db, owner_id, session.id, SendQuestion(
                    text=text, language=language, length="short", scope="selected" if doc_id else "library",
                    document_ids=[doc_id] if doc_id else [],
                )).messages[-1]

            pdf, video, orbits = documents
            english = ask("In osmosis, what moves across the membrane?", "en", pdf)
            assert english.answer_kind == "grounded" and "water" in english.text.casefold()
            assert [(item.document_id, item.page_number) for item in english.citations] == [(pdf, 2)]

            hindi = ask("परासरण में झिल्ली के आर-पार क्या जाता है?", "hi", video)
            assert hindi.answer_kind == "grounded" and any(word in hindi.text for word in ("पानी", "जल"))
            assert [(item.document_id, item.start_seconds, item.end_seconds)
                    for item in hindi.citations] == [(video, 12.0, 19.0)]

            translated_question = "सूर्य के चारों ओर ग्रह किस बल की वजह से परिक्रमा करते हैं?"
            translated = ask(translated_question, "hi", orbits)
            assert translated.answer_kind == "grounded", "Tutor abstained despite available cross-language evidence"
            assert any(word in translated.text for word in ("गुरुत्व", "आकर्षण"))
            assert [(item.document_id, item.page_number) for item in translated.citations] == [(orbits, 3)]

            same_video = ask("In osmosis, which substance crosses the selectively permeable membrane?", "en", video)
            assert same_video.answer_kind == "grounded" and "water" in same_video.text.casefold()
            assert [(item.document_id, item.start_seconds, item.end_seconds)
                    for item in same_video.citations] == [(video, 12.0, 19.0)]

            irrelevant = ask("What is the time complexity of merge sort?", "en", pdf)
            assert irrelevant.answer_kind == "insufficient" and not irrelevant.citations

            general = ask("What is the purpose of RAM in a computer?", "en")
            assert general.answer_kind == "general" and not general.citations
            assert "memory" in general.text.casefold()
    finally:
        with engine.begin() as connection:
            connection.execute(delete(User).where(User.id == owner_id))
        engine.dispose()

