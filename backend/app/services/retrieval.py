import re
from collections.abc import Iterable
from dataclasses import dataclass
from time import monotonic
from uuid import UUID

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.models.documents import Document, DocumentChunk
from app.schemas.chat import Citation
from app.services.ai_providers import EmbeddingSpec, embed
from app.services.ai_usage import record


@dataclass(frozen=True)
class Source:
    citation: Citation
    content: str


def sample_sources(db: Session, document: Document, limit: int = 10) -> dict[str, Source]:
    doc_id, filename = document.id, document.filename
    positions = list(db.scalars(select(DocumentChunk.id).where(DocumentChunk.document_id == doc_id)
                                .order_by(DocumentChunk.page_number, DocumentChunk.position)))
    count = min(limit, len(positions))
    if not count:
        return {}
    indices = [index * (len(positions) - 1) // max(count - 1, 1) for index in range(count)]
    chunks = db.execute(select(DocumentChunk.page_number, DocumentChunk.content, DocumentChunk.start_seconds, DocumentChunk.end_seconds).where(
        DocumentChunk.document_id == doc_id, DocumentChunk.id.in_([positions[index] for index in indices]),
    ).order_by(DocumentChunk.page_number, DocumentChunk.position)).all()
    return {f"S{index}": Source(Citation(document_id=doc_id, filename=filename, page_number=page, start_seconds=start, end_seconds=end), text[:2400])
            for index, (page, text, start, end) in enumerate(chunks, 1)}


def cited_source(db: Session, document: Document, page: int, start: float | None) -> dict[str, Source]:
    query = select(DocumentChunk).where(DocumentChunk.document_id == document.id, DocumentChunk.page_number == page)
    if start is not None:
        query = query.where(DocumentChunk.start_seconds == start)
    chunks = db.scalars(query.order_by(DocumentChunk.position).limit(6))
    return excerpts_from_chunks(document, chunks)


def short_selected_source(db: Session, owner_id: UUID, document_id: UUID) -> dict[str, Source]:
    document = db.scalar(select(Document).where(
        Document.id == document_id, Document.owner_id == owner_id, Document.status == "ready",
    ))
    if document is None:
        return {}
    limit = 6
    chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == document_id)
                        .order_by(DocumentChunk.page_number, DocumentChunk.position).limit(limit + 1)).all()
    if len(chunks) > limit:
        return {}
    return excerpts_from_chunks(document, chunks)


def excerpts_from_chunks(document: Document, chunks: Iterable[DocumentChunk]) -> dict[str, Source]:
    return {
        f"S{index}": Source(
            Citation(document_id=document.id, filename=document.filename, page_number=chunk.page_number,
                     start_seconds=chunk.start_seconds, end_seconds=chunk.end_seconds),
            chunk.content[:2400],
        )
        for index, chunk in enumerate(chunks, 1)
    }


TEXT_STOP_WORDS = frozenset(
    "the and are for was were with about from what when where does did how why would can could should "
    "tell explain this that these some your into through then there which them much more please source file "
    "document video pdf lecture question summary main ideas give करो क्या क्यों कैसे कौन कब में हैं बारे बताओ समझाओ".split()
)


def source_text_matches(db: Session, owner_id: UUID, query: str,
                        selected: tuple[UUID, ...] = ()) -> dict[str, Source]:
    words = re.findall(r"[\w\u0900-\u0963]+", query.casefold().replace("_", " "))
    terms = list(dict.fromkeys(word for word in words if 2 < len(word) <= 60 and word not in TEXT_STOP_WORDS))[:12]
    if not terms:
        return {}
    matches = [DocumentChunk.content.icontains(term, autoescape=True) for term in terms]
    score = sum(case((match, 1), else_=0) for match in matches)
    candidates = select(DocumentChunk, Document.filename).join(Document, DocumentChunk.document_id == Document.id).where(
        Document.owner_id == owner_id, Document.status == "ready", or_(*matches),
    )
    if selected:
        candidates = candidates.where(Document.id.in_(selected))
    rows = db.execute(candidates.order_by(
        score.desc(), DocumentChunk.page_number, DocumentChunk.position, DocumentChunk.document_id,
    ).limit(settings.rag_top_k)).all()
    return {
        f"S{index}": Source(
            Citation(document_id=chunk.document_id, filename=filename, page_number=chunk.page_number,
                     start_seconds=chunk.start_seconds, end_seconds=chunk.end_seconds),
            chunk.content[:2400],
        )
        for index, (chunk, filename) in enumerate(rows, 1)
    }


def study_excerpts(db: Session, document: Document, spec: EmbeddingSpec | None,
                   topic: str | None) -> dict[str, Source]:
    if not topic:
        return sample_sources(db, document)
    if spec is not None and document.embedding_key == spec.key:
        matches = retrieve(db, document.owner_id, spec, topic, [document.id])
        if matches:
            return matches
    return source_text_matches(db, document.owner_id, topic, (document.id,))


def relevant_chunks(db: Session, owner_id: UUID, spec: EmbeddingSpec, vector: list[float],
                    selected: list[UUID]) -> dict[str, Source]:
    embedding = DocumentChunk.embedding
    distance = case((func.vector_dims(embedding) == spec.dimensions, embedding.cosine_distance(vector)))
    rank = func.row_number().over(
        partition_by=(Document.id, DocumentChunk.page_number),
        order_by=(distance, DocumentChunk.id),
    ).label("page_rank")
    candidates = select(
        Document.id.label("document_id"), Document.filename, DocumentChunk.page_number,
        DocumentChunk.content, DocumentChunk.start_seconds, DocumentChunk.end_seconds, distance.label("distance"), rank,
    ).join(DocumentChunk, DocumentChunk.document_id == Document.id).where(
        Document.owner_id == owner_id, Document.status == "ready", Document.embedding_key == spec.key,
        embedding.is_not(None), distance <= 1 - settings.rag_min_similarity,
    )
    if selected:
        candidates = candidates.where(Document.id.in_(selected))
    page_matches = candidates.subquery()
    rows = db.execute(select(
        page_matches.c.document_id, page_matches.c.filename, page_matches.c.page_number, page_matches.c.content, page_matches.c.start_seconds, page_matches.c.end_seconds,
    ).where(page_matches.c.page_rank == 1).order_by(
        page_matches.c.distance, page_matches.c.document_id, page_matches.c.page_number,
    ).limit(settings.rag_top_k)).all()
    return {
        f"S{index}": Source(Citation(document_id=doc_id, filename=filename, page_number=page, start_seconds=start, end_seconds=end), content)
        for index, (doc_id, filename, page, content, start, end) in enumerate(rows, 1)
    }


def retrieve(db: Session, owner_id: UUID, spec: EmbeddingSpec | None, query: str,
             selected: list[UUID]) -> dict[str, Source]:
    if selected:
        documents = db.execute(select(Document.id, Document.status, Document.embedding_key).where(
            Document.owner_id == owner_id, Document.id.in_(selected), Document.status != "deleting",
        )).all()
        if len(documents) != len(selected):
            raise AppError(404, "document_not_found", "One of the selected sources is unavailable.")
        if any(status != "ready" for _, status, _ in documents):
            raise AppError(409, "source_not_ready", "Wait for the selected sources to finish processing.")
        if spec is None or any(key != spec.key for _, _, key in documents):
            return {}
    elif spec is None or db.scalar(select(Document.id).where(
        Document.owner_id == owner_id, Document.status == "ready", Document.embedding_key == spec.key,
    ).limit(1)) is None:
        return {}
    assert spec is not None
    db.rollback()
    started = monotonic()
    try:
        vector = embed(spec, [query], query=True)[0]
    except AppError as error:
        record(db, owner_id, "embed_question", spec.provider, started, error.code)
        return {}
    record(db, owner_id, "embed_question", spec.provider, started)
    return relevant_chunks(db, owner_id, spec, vector, selected)
