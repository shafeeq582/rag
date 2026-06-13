"""
Tests for the Chunker service.
"""

import pytest
from app.services.transcriber import TranscriptSegment
from app.services.chunker import Chunker, TranscriptChunk


# ── Helpers ────────────────────────────────────────────────

def make_segments(count: int, seg_duration: float = 30.0) -> list[TranscriptSegment]:
    """Generate N fake segments of equal duration with filler text."""
    return [
        TranscriptSegment(
            start=i * seg_duration,
            end=(i + 1) * seg_duration,
            text=f"This is segment number {i} with some filler text to pass minimum word count.",
        )
        for i in range(count)
    ]


VIDEO_ID = "test-video-uuid-1234"


# ── Basic chunking ─────────────────────────────────────────

def test_empty_segments_returns_empty():
    chunker = Chunker(chunk_duration_seconds=60)
    result = chunker.chunk_transcript([], VIDEO_ID)
    assert result == []


def test_single_segment_shorter_than_chunk_duration():
    """A video shorter than chunk_duration should produce exactly one chunk."""
    segments = make_segments(1, seg_duration=20.0)
    chunker = Chunker(chunk_duration_seconds=60)
    chunks = chunker.chunk_transcript(segments, VIDEO_ID)
    assert len(chunks) == 1
    assert chunks[0].start_time == 0.0
    assert chunks[0].end_time == pytest.approx(20.0)
    assert chunks[0].source_type == "transcript"


def test_10_segments_of_30s_produces_reasonable_chunks():
    """
    10 segments × 30s = 300s total.
    With 60s chunks and 10s overlap, expect roughly 5–6 chunks.
    """
    segments = make_segments(10, seg_duration=30.0)
    chunker = Chunker(chunk_duration_seconds=60, overlap_seconds=10)
    chunks = chunker.chunk_transcript(segments, VIDEO_ID)
    assert 4 <= len(chunks) <= 7, f"Expected 4-7 chunks, got {len(chunks)}"


def test_chunk_indexes_are_sequential():
    segments = make_segments(8, seg_duration=30.0)
    chunker = Chunker(chunk_duration_seconds=60, overlap_seconds=10)
    chunks = chunker.chunk_transcript(segments, VIDEO_ID)
    for expected_idx, chunk in enumerate(chunks):
        assert chunk.chunk_index == expected_idx


def test_chunks_have_correct_video_id():
    segments = make_segments(4, seg_duration=30.0)
    chunker = Chunker(chunk_duration_seconds=60)
    chunks = chunker.chunk_transcript(segments, VIDEO_ID)
    for chunk in chunks:
        assert chunk.video_id == VIDEO_ID


def test_chunk_text_is_non_empty():
    segments = make_segments(4, seg_duration=30.0)
    chunker = Chunker(chunk_duration_seconds=60)
    chunks = chunker.chunk_transcript(segments, VIDEO_ID)
    for chunk in chunks:
        assert len(chunk.text.strip()) > 0


# ── Overlap ────────────────────────────────────────────────

def test_adjacent_chunks_overlap_in_time():
    """
    With overlap > 0, the end of chunk N should be >= start of chunk N+1.
    This verifies overlap is applied.
    """
    segments = make_segments(10, seg_duration=30.0)
    chunker = Chunker(chunk_duration_seconds=60, overlap_seconds=15)
    chunks = chunker.chunk_transcript(segments, VIDEO_ID)

    if len(chunks) >= 2:
        for i in range(len(chunks) - 1):
            # chunk[i] end should be after chunk[i+1] start (overlap)
            assert chunks[i].end_time > chunks[i + 1].start_time, (
                f"Chunk {i} end={chunks[i].end_time} not overlapping "
                f"chunk {i+1} start={chunks[i+1].start_time}"
            )


# ── Timestamps ─────────────────────────────────────────────

def test_timestamps_are_from_underlying_segments():
    """Chunk start/end must come from segment timestamps, not inferred."""
    segments = make_segments(3, seg_duration=30.0)
    chunker = Chunker(chunk_duration_seconds=60)
    chunks = chunker.chunk_transcript(segments, VIDEO_ID)
    # First chunk must start at segment[0].start = 0.0
    assert chunks[0].start_time == pytest.approx(0.0)
