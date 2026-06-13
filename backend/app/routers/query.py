"""
Query, summarize, and timeline-search endpoints.
"""

import logging
import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.video import VideoFile
from app.models.chunk import Chunk
from app.models.session import ChatSession, ChatMessage
from app.schemas.query import (
    QueryRequest,
    QueryResponse,
    SummaryResponse,
    TimelineSearchRequest,
    TimelineSearchResponse,
    TimelineOccurrence,
    SourceCitation,
)
from app.schemas.chunk import ChunkResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/videos", tags=["query"])


def _get_rag_engine():
    """Lazy-initialize RAG engine (models loaded once at first use)."""
    from app.services.embedder import TextEmbedder
    from app.services.vector_store import FAISSVectorStore
    from app.services.retriever import Retriever
    from app.services.llm_client import LLMClient
    from app.services.rag_engine import RAGEngine

    embedder = TextEmbedder(model_name=settings.embedding_model)
    vector_store = FAISSVectorStore(
        dimension=embedder.get_dimension(),
        index_path=settings.faiss_index_path,
    )
    retriever = Retriever(embedder, vector_store)
    llm = LLMClient(provider=settings.llm_provider, model=settings.llm_model)
    return RAGEngine(retriever=retriever, llm=llm)


@router.post("/{video_id}/query", response_model=QueryResponse)
async def query_video(
    video_id: uuid.UUID,
    body: QueryRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Ask a natural language question about a video.

    Returns an AI-generated answer with source citations and timestamps.
    Creates or continues a chat session for multi-turn conversation.
    """
    video = await _require_completed_video(db, video_id)

    # ── Get or create chat session ────────────────────────
    session = await _get_or_create_session(db, video_id, body.session_id)

    # ── Load chat history for this session ────────────────
    history_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.asc())
        .limit(8)   # last 4 pairs
    )
    history_msgs = history_result.scalars().all()
    chat_history = [
        {"role": msg.role, "content": msg.content}
        for msg in history_msgs
    ]

    # ── Save user message ─────────────────────────────────
    user_msg = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        role="user",
        content=body.question,
    )
    db.add(user_msg)
    await db.flush()

    # ── Run RAG ───────────────────────────────────────────
    t0 = time.perf_counter()
    rag_engine = _get_rag_engine()

    try:
        rag_response = await rag_engine.answer_question(
            question=body.question,
            video_id=str(video_id),
            chat_history=chat_history,
            top_k=body.top_k,
            filter_speaker=body.filter_speaker,
        )
    except Exception as exc:
        logger.exception(f"RAG query failed for video {video_id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Query failed: {str(exc)[:200]}",
        )

    processing_time_ms = int((time.perf_counter() - t0) * 1000)

    # ── Save assistant message ────────────────────────────
    chunk_ids = [str(r.faiss_id) for r in rag_response.retrieved_chunks]
    assistant_msg = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        role="assistant",
        content=rag_response.answer,
        retrieved_chunk_ids=chunk_ids,
    )
    db.add(assistant_msg)
    await db.commit()

    # ── Build response ────────────────────────────────────
    # Fetch full Chunk DB records for retrieved faiss_ids
    faiss_ids = [r.faiss_id for r in rag_response.retrieved_chunks]
    chunk_records = []
    if faiss_ids:
        chunks_result = await db.execute(
            select(Chunk).where(
                Chunk.video_id == video_id,
                Chunk.faiss_index_id.in_(faiss_ids),
            )
        )
        chunk_records = chunks_result.scalars().all()

    return QueryResponse(
        answer=rag_response.answer,
        retrieved_chunks=[ChunkResponse.model_validate(c) for c in chunk_records],
        sources=rag_response.sources,
        session_id=session.id,
        processing_time_ms=processing_time_ms,
        confidence=rag_response.confidence,
    )


@router.post("/{video_id}/summarize", response_model=SummaryResponse)
async def summarize_video(
    video_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """
    Generate a structured summary of the video's transcript.
    Result is generated fresh each call (add Redis caching in production).
    """
    await _require_completed_video(db, video_id)

    # Load all transcript chunks
    result = await db.execute(
        select(Chunk)
        .where(
            Chunk.video_id == video_id,
            Chunk.source_type == "transcript",
        )
        .order_by(Chunk.chunk_index.asc())
    )
    db_chunks = result.scalars().all()

    if not db_chunks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No transcript chunks found for this video.",
        )

    # Convert DB Chunk → TranscriptChunk dataclass
    from app.services.chunker import TranscriptChunk
    transcript_chunks = [
        TranscriptChunk(
            chunk_index=c.chunk_index,
            video_id=str(video_id),
            text=c.text,
            start_time=c.start_time or 0.0,
            end_time=c.end_time or 0.0,
        )
        for c in db_chunks
    ]

    rag_engine = _get_rag_engine()
    try:
        summary = await rag_engine.summarize_video(str(video_id), transcript_chunks)
    except Exception as exc:
        logger.exception(f"Summarization failed for video {video_id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Summarization failed: {str(exc)[:200]}",
        )

    return summary


@router.post("/{video_id}/timeline-search", response_model=TimelineSearchResponse)
async def timeline_search(
    video_id: uuid.UUID,
    body: TimelineSearchRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Find all moments in the video where a topic or keyword was discussed.
    Returns a list of timestamps with surrounding context.
    """
    await _require_completed_video(db, video_id)

    from app.services.embedder import TextEmbedder
    from app.services.vector_store import FAISSVectorStore
    from app.services.retriever import Retriever

    embedder = TextEmbedder(model_name=settings.embedding_model)
    vector_store = FAISSVectorStore(
        dimension=embedder.get_dimension(),
        index_path=settings.faiss_index_path,
    )
    retriever = Retriever(embedder, vector_store)

    occurrences_raw = retriever.retrieve_for_timeline(body.keyword, str(video_id))

    occurrences = [
        TimelineOccurrence(
            timestamp_seconds=o["timestamp_seconds"],
            timestamp_formatted=o["timestamp_formatted"],
            context=o["context_snippet"],
        )
        for o in occurrences_raw
    ]

    return TimelineSearchResponse(
        query=body.keyword,
        occurrences=occurrences,
        total_found=len(occurrences),
    )


# ── Helpers ────────────────────────────────────────────────

async def _require_completed_video(
    db: AsyncSession, video_id: uuid.UUID
) -> VideoFile:
    result = await db.execute(
        select(VideoFile).where(VideoFile.id == video_id)
    )
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video {video_id} not found.",
        )
    if video.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Video is not ready (status='{video.status}'). "
                "Wait for processing to complete."
            ),
        )
    return video


async def _get_or_create_session(
    db: AsyncSession,
    video_id: uuid.UUID,
    session_id: Optional[uuid.UUID],
) -> ChatSession:
    if session_id:
        result = await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        existing = result.scalar_one_or_none()
        if existing:
            return existing

    new_session = ChatSession(id=uuid.uuid4(), video_id=video_id)
    db.add(new_session)
    await db.flush()
    return new_session
