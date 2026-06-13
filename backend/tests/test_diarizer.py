"""
Tests for SpeakerDiarizer — focuses on speaker assignment logic,
which doesn't require pyannote to be installed.
"""

import pytest

from app.services.transcriber import TranscriptSegment
from app.services.diarizer import SpeakerDiarizer, SpeakerSegment


# ── Fixtures ────────────────────────────────────────────────

@pytest.fixture
def diarizer_no_token():
    """Diarizer without a HF token — should mark itself unavailable."""
    return SpeakerDiarizer(use_auth_token=None)


def make_transcript_segs():
    return [
        TranscriptSegment(start=0.0,  end=5.0,  text="Hello everyone welcome."),
        TranscriptSegment(start=5.0,  end=12.0, text="Today we discuss AI."),
        TranscriptSegment(start=12.0, end=20.0, text="Let me hand over to Jane."),
        TranscriptSegment(start=20.0, end=30.0, text="Thanks, I will cover deep learning."),
        TranscriptSegment(start=30.0, end=38.0, text="Neural networks are powerful."),
    ]


def make_speaker_segs():
    return [
        SpeakerSegment(speaker="SPEAKER_00", start=0.0,  end=18.0),
        SpeakerSegment(speaker="SPEAKER_01", start=18.0, end=40.0),
    ]


# ── Availability ────────────────────────────────────────────

def test_diarizer_unavailable_without_token(diarizer_no_token):
    assert diarizer_no_token.available is False


def test_diarize_returns_empty_when_unavailable(diarizer_no_token, tmp_path):
    fake_audio = str(tmp_path / "fake.wav")
    open(fake_audio, "w").close()
    result = diarizer_no_token.diarize(fake_audio)
    assert result == []


# ── assign_speakers_to_segments ─────────────────────────────

def test_assign_speakers_correct_overlap():
    """
    Transcript segs 0–2 overlap with SPEAKER_00 (0–18s).
    Transcript segs 3–4 overlap with SPEAKER_01 (18–40s).
    """
    d = SpeakerDiarizer.__new__(SpeakerDiarizer)  # skip __init__
    d.available = False
    d._pipeline = None
    d._cache = {}

    t_segs = make_transcript_segs()
    s_segs = make_speaker_segs()

    result = d.assign_speakers_to_segments(t_segs, s_segs)

    assert result[0].speaker == "SPEAKER_00"   # 0–5s → inside 0–18
    assert result[1].speaker == "SPEAKER_00"   # 5–12s → inside 0–18
    assert result[2].speaker == "SPEAKER_00"   # 12–20s → mostly inside 0–18
    assert result[3].speaker == "SPEAKER_01"   # 20–30s → inside 18–40
    assert result[4].speaker == "SPEAKER_01"   # 30–38s → inside 18–40


def test_assign_speakers_empty_speaker_segs():
    d = SpeakerDiarizer.__new__(SpeakerDiarizer)
    d.available = False
    d._pipeline = None
    d._cache = {}

    t_segs = make_transcript_segs()
    result = d.assign_speakers_to_segments(t_segs, [])
    # Should return unchanged (no speakers assigned)
    assert result == t_segs
    for seg in result:
        assert seg.speaker is None


def test_assign_speakers_no_overlap_gives_unknown():
    d = SpeakerDiarizer.__new__(SpeakerDiarizer)
    d.available = False
    d._pipeline = None
    d._cache = {}

    t_segs = [TranscriptSegment(start=100.0, end=110.0, text="No speaker here.")]
    s_segs = [SpeakerSegment(speaker="SPEAKER_00", start=0.0, end=5.0)]

    result = d.assign_speakers_to_segments(t_segs, s_segs)
    assert result[0].speaker == "UNKNOWN"


# ── get_speaker_summary ─────────────────────────────────────

def test_get_speaker_summary_correct_totals():
    d = SpeakerDiarizer.__new__(SpeakerDiarizer)

    t_segs = make_transcript_segs()
    s_segs = make_speaker_segs()
    # Manually assign speakers for summary test
    t_segs[0].speaker = "SPEAKER_00"
    t_segs[1].speaker = "SPEAKER_00"
    t_segs[2].speaker = "SPEAKER_00"
    t_segs[3].speaker = "SPEAKER_01"
    t_segs[4].speaker = "SPEAKER_01"

    summary = d.get_speaker_summary(t_segs)

    assert "SPEAKER_00" in summary
    assert "SPEAKER_01" in summary
    assert summary["SPEAKER_00"]["segment_count"] == 3
    assert summary["SPEAKER_01"]["segment_count"] == 2
    # SPEAKER_00 total time = (5-0) + (12-5) + (20-12) = 5 + 7 + 8 = 20s
    assert abs(summary["SPEAKER_00"]["total_time"] - 20.0) < 0.01


def test_get_speaker_summary_empty():
    d = SpeakerDiarizer.__new__(SpeakerDiarizer)
    result = d.get_speaker_summary([])
    assert result == {}
