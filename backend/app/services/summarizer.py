"""
Summarizer — thin wrapper around RAGEngine.summarize_video().
Adds token estimation and progress reporting.
"""

import logging
from typing import Callable, List, Optional

from app.services.chunker import TranscriptChunk
from app.schemas.query import SummaryResponse

logger = logging.getLogger(__name__)

WORDS_PER_TOKEN = 0.75
TOKEN_WARN_THRESHOLD = 4000


class Summarizer:
    """
    Wraps RAGEngine summarization with pre-flight token estimation
    and optional chunk-by-chunk progress callbacks.
    """

    def __init__(self, rag_engine):
        self.rag_engine = rag_engine

    async def summarize(
        self,
        video_id: str,
        transcript_chunks: List[TranscriptChunk],
        progress_callback: Optional[Callable] = None,
    ) -> SummaryResponse:
        """
        Summarize a video's transcript with progress reporting.

        Args:
            video_id: UUID string of the video.
            transcript_chunks: All transcript chunks for this video.
            progress_callback: Optional async callable(percent: int, stage: str).

        Returns:
            SummaryResponse with structured summary fields.
        """
        if not transcript_chunks:
            logger.warning(f"No transcript chunks for video {video_id}")
            return SummaryResponse(
                title="No Content",
                main_topics=[],
                key_points=[],
                conclusion="No transcript content was found.",
                total_duration="0 seconds",
            )

        # Estimate token count before sending to LLM
        full_text = " ".join(c.text for c in transcript_chunks)
        word_count = len(full_text.split())
        estimated_tokens = int(word_count * WORDS_PER_TOKEN)

        logger.info(
            f"Summarizer: video={video_id} "
            f"chunks={len(transcript_chunks)} "
            f"words≈{word_count} tokens≈{estimated_tokens}"
        )

        if estimated_tokens > TOKEN_WARN_THRESHOLD:
            logger.warning(
                f"Transcript is ~{estimated_tokens} tokens — "
                f"map-reduce will be used (may take longer)."
            )

        if progress_callback:
            await progress_callback(10, "Starting summarization...")

        result = await self.rag_engine.summarize_video(
            video_id=video_id,
            transcript_chunks=transcript_chunks,
            progress_callback=progress_callback,
        )

        if progress_callback:
            await progress_callback(100, "Summary complete.")

        return result
