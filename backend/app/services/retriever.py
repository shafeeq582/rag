"""
Retriever — orchestrates embedding + FAISS search for RAG queries.
Also handles bulk indexing of video chunks into the vector store.
"""

import logging
import uuid
from typing import List, Optional

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.embedder import TextEmbedder
from app.services.vector_store import FAISSVectorStore, SearchResult
from app.services.chunker import TranscriptChunk
from app.services.captioner import VisualChunk
from app.utils.time_utils import seconds_to_timestamp

logger = logging.getLogger(__name__)


class Retriever:
    """
    High-level retrieval interface for the RAG pipeline.
    Combines semantic (FAISS) and keyword search with deduplication.
    """

    def __init__(self, embedder: TextEmbedder, vector_store: FAISSVectorStore):
        self.embedder = embedder
        self.vector_store = vector_store

    # ── Query-time retrieval ───────────────────────────────

    def retrieve(
        self,
        question: str,
        video_id: str,
        top_k: int = 5,
        filter_speaker: Optional[str] = None,
    ) -> List[SearchResult]:
        """
        Retrieve the most relevant chunks for a natural language question.

        Pipeline:
        1. Embed the question.
        2. Semantic search via FAISS.
        3. If results < top_k, supplement with keyword search.
        4. Optionally filter by speaker label.
        5. Deduplicate by chunk_index.
        6. Return top_k results sorted by score.

        Args:
            question: User's natural language question.
            video_id: Restrict search to this video's chunks.
            top_k: Maximum number of results to return.
            filter_speaker: If set, only return chunks containing this speaker label.

        Returns:
            List of SearchResult, best matches first.
        """
        query_vec = self.embedder.embed_text(question)
        results = self.vector_store.search(query_vec, top_k=top_k * 2, video_id=video_id)

        # Supplement with keyword search if semantic results are sparse
        if len(results) < top_k:
            keyword_results = self.vector_store.search_by_keyword(question, video_id)
            # Merge, avoiding duplicates already in results
            seen_ids = {r.faiss_id for r in results}
            for kr in keyword_results:
                if kr.faiss_id not in seen_ids:
                    results.append(kr)
                    seen_ids.add(kr.faiss_id)

        # Optional speaker filter
        if filter_speaker:
            results = [
                r for r in results
                if filter_speaker.lower() in r.text.lower()
            ]

        # Deduplicate by chunk_index (same chunk can appear via both paths)
        seen_chunks: set = set()
        deduped: List[SearchResult] = []
        for r in results:
            key = (r.video_id, r.chunk_index)
            if key not in seen_chunks:
                deduped.append(r)
                seen_chunks.add(key)

        deduped.sort(key=lambda r: r.score, reverse=True)
        final = deduped[:top_k]

        logger.info(
            f"Retrieval for video {video_id}: "
            f"{len(final)} results (top score={final[0].score:.3f})"
            if final else
            f"Retrieval for video {video_id}: 0 results"
        )
        return final

    def retrieve_for_timeline(
        self,
        keyword: str,
        video_id: str,
    ) -> List[dict]:
        """
        Find all moments in the video where a topic/keyword was discussed.
        Returns results sorted by timestamp for timeline display.

        Args:
            keyword: Topic or word to search for.
            video_id: Video to search within.

        Returns:
            List of dicts with keys:
              timestamp_seconds, timestamp_formatted, context_snippet
        """
        results = self.vector_store.search_by_keyword(keyword, video_id)
        occurrences = []
        for r in results:
            snippet = r.text[:150].strip()
            if len(r.text) > 150:
                snippet += "..."
            occurrences.append(
                {
                    "timestamp_seconds": r.start_time,
                    "timestamp_formatted": seconds_to_timestamp(r.start_time),
                    "context_snippet": snippet,
                }
            )
        # Already sorted by start_time from search_by_keyword
        return occurrences

    # ── Indexing ───────────────────────────────────────────

    async def index_video_chunks(
        self,
        transcript_chunks: List[TranscriptChunk],
        visual_chunks: List[VisualChunk],
        video_id: str,
        db_session: AsyncSession,
    ) -> int:
        """
        Embed and index all chunks for a video, then update DB records
        with their assigned FAISS IDs.

        Args:
            transcript_chunks: From Chunker.chunk_transcript().
            visual_chunks: From ImageCaptioner.to_chunks().
            video_id: UUID string of the parent video.
            db_session: Active async DB session for updating Chunk records.

        Returns:
            Total number of chunks indexed.
        """
        from app.models.chunk import Chunk

        all_chunks = [*transcript_chunks, *visual_chunks]
        if not all_chunks:
            logger.warning(f"No chunks to index for video {video_id}")
            return 0

        texts = [c.text for c in all_chunks]
        logger.info(f"Embedding {len(texts)} chunks for video {video_id}")

        embeddings = self.embedder.embed_batch(texts)
        faiss_ids = self.vector_store.add_chunks(all_chunks, embeddings, video_id)

        # Update faiss_index_id on each Chunk DB record
        # We match by chunk_index + source_type since DB rows were saved earlier
        vid_uuid = uuid.UUID(str(video_id)) if isinstance(video_id, str) else video_id

        for chunk, fid in zip(all_chunks, faiss_ids):
            await db_session.execute(
                update(Chunk)
                .where(
                    Chunk.video_id == vid_uuid,
                    Chunk.chunk_index == chunk.chunk_index,
                    Chunk.source_type == chunk.source_type,
                )
                .values(faiss_index_id=fid)
            )

        await db_session.commit()
        logger.info(
            f"Indexed {len(all_chunks)} chunks for video {video_id} "
            f"({len(transcript_chunks)} transcript, {len(visual_chunks)} visual)"
        )
        return len(all_chunks)
