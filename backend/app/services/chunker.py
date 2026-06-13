"""
Transcript chunking service.
Groups TranscriptSegments into time-bounded TranscriptChunks for indexing.
"""

import logging
from dataclasses import dataclass, field
from typing import List, Optional

from app.services.transcriber import TranscriptSegment

logger = logging.getLogger(__name__)


@dataclass
class TranscriptChunk:
    """A time-bounded block of transcript text, ready for embedding."""
    chunk_index: int
    video_id: str
    text: str
    start_time: float
    end_time: float
    source_type: str = "transcript"
    segment_count: int = 0
    speaker: Optional[str] = None   # set if all segments share one speaker


class Chunker:
    """
    Groups transcript segments into fixed-duration, overlapping chunks.
    Overlap ensures context continuity at chunk boundaries.
    """

    def __init__(
        self,
        chunk_duration_seconds: int = 60,
        overlap_seconds: int = 10,
        min_words: int = 10,
    ):
        """
        Args:
            chunk_duration_seconds: Target duration per chunk in seconds.
            overlap_seconds: How many seconds of overlap between adjacent chunks.
            min_words: Discard chunks with fewer than this many words.
        """
        self.chunk_duration = chunk_duration_seconds
        self.overlap = overlap_seconds
        self.min_words = min_words

    def chunk_transcript(
        self,
        segments: List[TranscriptSegment],
        video_id: str,
    ) -> List[TranscriptChunk]:
        """
        Group transcript segments into time-based, overlapping chunks.

        Algorithm:
        - Advance through segments, accumulating until the window fills.
        - On fill (or end of segments), emit a chunk.
        - Next chunk starts at (current_chunk_end - overlap_seconds).

        Args:
            segments: Ordered list of TranscriptSegment from Transcriber.
            video_id: UUID string of the parent video.

        Returns:
            List of TranscriptChunk ordered by start time.
        """
        if not segments:
            logger.warning(f"No segments provided for video {video_id}")
            return []

        chunks: List[TranscriptChunk] = []
        chunk_index = 0
        i = 0                       # pointer into segments list

        while i < len(segments):
            window_start = segments[i].start
            window_end = window_start + self.chunk_duration

            # Accumulate segments that fall within this window
            window_segs: List[TranscriptSegment] = []
            j = i
            while j < len(segments) and segments[j].start < window_end:
                window_segs.append(segments[j])
                j += 1

            if not window_segs:
                i += 1
                continue

            chunk_text = " ".join(s.text for s in window_segs).strip()

            # Skip if too short
            if len(chunk_text.split()) < self.min_words:
                i = j if j > i else i + 1
                continue

            actual_end = window_segs[-1].end

            # Detect dominant speaker (if diarized)
            speaker = self._dominant_speaker(window_segs)
            if speaker:
                chunk_text = f"[{speaker}] {chunk_text}"

            chunks.append(
                TranscriptChunk(
                    chunk_index=chunk_index,
                    video_id=video_id,
                    text=chunk_text,
                    start_time=round(window_segs[0].start, 3),
                    end_time=round(actual_end, 3),
                    segment_count=len(window_segs),
                    speaker=speaker,
                )
            )
            chunk_index += 1

            # Find the next start point respecting overlap
            overlap_start = actual_end - self.overlap
            # Advance i to the first segment that starts after overlap_start
            next_i = j
            for k in range(i, j):
                if segments[k].start >= overlap_start:
                    next_i = k
                    break
            # Ensure forward progress
            i = max(next_i, i + 1)

        logger.info(
            f"Chunking complete for video {video_id}: "
            f"{len(segments)} segments → {len(chunks)} chunks "
            f"(duration={self.chunk_duration}s, overlap={self.overlap}s)"
        )
        return chunks

    @staticmethod
    def _dominant_speaker(segments: List[TranscriptSegment]) -> Optional[str]:
        """
        Return the speaker label if all segments share one speaker, else None.
        """
        speakers = {s.speaker for s in segments if s.speaker}
        if len(speakers) == 1:
            return speakers.pop()
        return None

    def chunk_by_topic(
        self,
        segments: List[TranscriptSegment],
        video_id: str,
    ) -> List[TranscriptChunk]:
        """
        Advanced: create chunks at semantic topic boundaries detected via
        cosine-similarity drops between consecutive segments.

        Falls back to chunk_transcript() if sentence-transformers is unavailable.

        TODO: Implement full topic-boundary detection using SentenceTransformer
              embeddings and similarity threshold of 0.4.
        """
        logger.warning(
            "chunk_by_topic is not yet fully implemented; "
            "falling back to time-based chunking."
        )
        return self.chunk_transcript(segments, video_id)
