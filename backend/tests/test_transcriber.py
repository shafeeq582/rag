"""
Tests for Transcriber and TranscriptSegment.
Uses a programmatically generated silent WAV as fixture.
"""

import struct
import wave
import os
import pytest
import tempfile

from app.services.transcriber import TranscriptSegment, Transcriber


# ── Fixtures ───────────────────────────────────────────────

def _make_silent_wav(path: str, duration_seconds: float = 5.0, sample_rate: int = 16000):
    """Write a silent mono 16kHz WAV file to path."""
    n_frames = int(duration_seconds * sample_rate)
    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)       # 16-bit PCM
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)


@pytest.fixture
def silent_wav(tmp_path):
    wav_path = str(tmp_path / "silence.wav")
    _make_silent_wav(wav_path, duration_seconds=5.0)
    return wav_path


# ── TranscriptSegment tests ────────────────────────────────

def test_transcript_segment_creation():
    seg = TranscriptSegment(start=0.0, end=3.5, text="Hello world")
    assert seg.start == 0.0
    assert seg.end == 3.5
    assert seg.text == "Hello world"
    assert seg.speaker is None


def test_transcript_segment_with_speaker():
    seg = TranscriptSegment(start=1.0, end=4.0, text="Testing", speaker="SPEAKER_00")
    assert seg.speaker == "SPEAKER_00"


# ── get_full_text tests ────────────────────────────────────

def test_get_full_text_concatenation():
    segments = [
        TranscriptSegment(start=0.0, end=2.0, text="Hello"),
        TranscriptSegment(start=2.0, end=4.0, text="world"),
        TranscriptSegment(start=4.0, end=6.0, text="today"),
    ]
    t = Transcriber.__new__(Transcriber)   # skip __init__ (no model needed)
    result = t.get_full_text(segments)
    assert result == "Hello world today"


def test_get_full_text_empty():
    t = Transcriber.__new__(Transcriber)
    assert t.get_full_text([]) == ""


# ── _clean_text tests ──────────────────────────────────────

def test_clean_text_removes_noise_markers():
    cleaned = Transcriber._clean_text("[MUSIC] hello [NOISE] world")
    assert "[MUSIC]" not in cleaned
    assert "[NOISE]" not in cleaned
    assert "hello" in cleaned
    assert "world" in cleaned


def test_clean_text_normalizes_whitespace():
    cleaned = Transcriber._clean_text("  too   many   spaces  ")
    assert cleaned == "too many spaces"


# ── Live transcription test (requires faster-whisper) ─────

@pytest.mark.skipif(
    os.environ.get("CI") == "true",
    reason="Skipping live Whisper test in CI (no model downloaded)",
)
def test_transcribe_silent_audio_returns_list(silent_wav):
    """
    A silent file should return an empty or near-empty list (VAD filters silence).
    This test verifies the pipeline runs without error.
    """
    transcriber = Transcriber(model_size="tiny", device="cpu")
    segments = transcriber.transcribe(silent_wav)
    assert isinstance(segments, list)
    # Silent audio may produce 0 segments due to VAD filtering — that's correct
    for seg in segments:
        assert isinstance(seg, TranscriptSegment)
        assert seg.start <= seg.end
        assert len(seg.text) >= 2
