"""
Speaker diarization using pyannote.audio.
Assigns speaker labels to transcript segments based on time overlap.
Optional feature — controlled by ENABLE_DIARIZATION in config.
"""

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional

from app.services.transcriber import TranscriptSegment

logger = logging.getLogger(__name__)


@dataclass
class SpeakerSegment:
    """A time span attributed to a single speaker."""
    speaker: str      # e.g. "SPEAKER_00", "SPEAKER_01"
    start: float      # seconds
    end: float        # seconds


class SpeakerDiarizer:
    """
    Wraps pyannote.audio pipeline for speaker diarization.
    Gracefully degrades if pyannote is not installed or no HF token provided.
    """

    def __init__(self, use_auth_token: Optional[str] = None):
        """
        Args:
            use_auth_token: HuggingFace access token. Required to download
                            pyannote models (free — accept terms at hf.co).
        """
        self.available = False
        self._pipeline = None
        self._cache: Dict[str, List[SpeakerSegment]] = {}

        try:
            import torch
            from pyannote.audio import Pipeline

            if not use_auth_token:
                logger.warning(
                    "HUGGINGFACE_TOKEN not set — speaker diarization disabled. "
                    "Set HUGGINGFACE_TOKEN in .env and ENABLE_DIARIZATION=true."
                )
                return

            device = "cuda" if torch.cuda.is_available() else "cpu"
            logger.info(f"Loading pyannote diarization pipeline on {device}...")

            self._pipeline = Pipeline.from_pretrained(
                "pyannote/speaker-diarization-3.1",
                use_auth_token=use_auth_token,
            )
            self._pipeline.to(torch.device(device))
            self.available = True
            logger.info("Speaker diarization pipeline loaded.")

        except ImportError:
            logger.warning(
                "pyannote.audio is not installed — speaker diarization disabled. "
                "Install with: pip install pyannote.audio"
            )
        except Exception as exc:
            logger.warning(f"Failed to load diarization pipeline: {exc}")

    def diarize(self, audio_path: str) -> List[SpeakerSegment]:
        """
        Run speaker diarization on an audio file.

        Args:
            audio_path: Path to a mono WAV audio file.

        Returns:
            List of SpeakerSegment sorted by start time.
            Returns [] if diarization is unavailable.
        """
        if not self.available or self._pipeline is None:
            return []

        # Return cached result if already processed
        if audio_path in self._cache:
            logger.debug(f"Returning cached diarization for {audio_path}")
            return self._cache[audio_path]

        logger.info(f"Running diarization on {audio_path}")

        try:
            diarization = self._pipeline(audio_path)
        except Exception as exc:
            logger.error(f"Diarization failed for {audio_path}: {exc}")
            return []

        segments: List[SpeakerSegment] = []
        for turn, _, speaker in diarization.itertracks(yield_label=True):
            segments.append(
                SpeakerSegment(
                    speaker=speaker,
                    start=round(turn.start, 3),
                    end=round(turn.end, 3),
                )
            )

        segments.sort(key=lambda s: s.start)
        self._cache[audio_path] = segments

        logger.info(
            f"Diarization complete: {len(segments)} segments, "
            f"{len({s.speaker for s in segments})} speakers"
        )
        return segments

    def assign_speakers_to_segments(
        self,
        transcript_segments: List[TranscriptSegment],
        speaker_segments: List[SpeakerSegment],
    ) -> List[TranscriptSegment]:
        """
        Assign speaker labels to transcript segments via maximum overlap.

        For each transcript segment, finds the speaker segment with
        the longest overlapping time span and assigns that speaker label.
        Segments with no overlap are marked "UNKNOWN".

        Args:
            transcript_segments: Output of Transcriber.transcribe().
            speaker_segments: Output of SpeakerDiarizer.diarize().

        Returns:
            Same list with .speaker field populated on each segment.
        """
        if not speaker_segments:
            return transcript_segments

        for tseg in transcript_segments:
            best_speaker = "UNKNOWN"
            best_overlap = 0.0

            for sseg in speaker_segments:
                # Calculate overlap between [tseg.start, tseg.end] and [sseg.start, sseg.end]
                overlap_start = max(tseg.start, sseg.start)
                overlap_end = min(tseg.end, sseg.end)
                overlap = max(0.0, overlap_end - overlap_start)

                if overlap > best_overlap:
                    best_overlap = overlap
                    best_speaker = sseg.speaker

            tseg.speaker = best_speaker

        assigned = sum(1 for s in transcript_segments if s.speaker != "UNKNOWN")
        logger.info(
            f"Speaker assignment: {assigned}/{len(transcript_segments)} segments assigned"
        )
        return transcript_segments

    def get_speaker_summary(
        self,
        segments: List[TranscriptSegment],
    ) -> Dict[str, Dict]:
        """
        Compute per-speaker speaking time and segment counts.

        Args:
            segments: Speaker-annotated transcript segments.

        Returns:
            Dict keyed by speaker label:
            {
                "SPEAKER_00": {"total_time": 234.5, "segment_count": 42},
                ...
            }
        """
        summary: Dict[str, Dict] = {}

        for seg in segments:
            spk = seg.speaker or "UNKNOWN"
            duration = seg.end - seg.start
            if spk not in summary:
                summary[spk] = {"total_time": 0.0, "segment_count": 0}
            summary[spk]["total_time"] = round(
                summary[spk]["total_time"] + duration, 3
            )
            summary[spk]["segment_count"] += 1

        return summary
