"""
Speech-to-text transcription using faster-whisper.
Produces a list of time-stamped TranscriptSegment objects.
"""

import logging
import re
import time
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)

# Patterns to strip from Whisper output (music markers, background noise tags)
_NOISE_PATTERN = re.compile(
    r"\[(?:MUSIC|NOISE|APPLAUSE|LAUGHTER|SILENCE|BLANK_AUDIO|.*?)\]",
    re.IGNORECASE,
)


@dataclass
class TranscriptSegment:
    """A single time-stamped segment of transcribed speech."""
    start: float          # seconds
    end: float            # seconds
    text: str             # cleaned transcript text
    speaker: Optional[str] = None   # filled in by diarizer if enabled


class Transcriber:
    """
    Wraps faster-whisper WhisperModel with a singleton model cache.
    Converts audio files into lists of TranscriptSegment.
    """

    _model = None          # class-level cache — avoids reloading per request
    _model_size: str = ""

    @classmethod
    def load_model(cls, model_size: str = "base", device: str = "cpu") -> None:
        """
        Load (or reuse) the faster-whisper model.

        Args:
            model_size: One of tiny | base | small | medium | large-v2
            device: "cpu" or "cuda"
        """
        if cls._model is not None and cls._model_size == model_size:
            logger.debug(f"Reusing cached Whisper model: {model_size}")
            return

        from faster_whisper import WhisperModel

        logger.info(f"Loading Whisper model: {model_size} on {device}")
        t0 = time.perf_counter()

        compute_type = "int8" if device == "cpu" else "float16"
        cls._model = WhisperModel(model_size, device=device, compute_type=compute_type)
        cls._model_size = model_size

        elapsed = time.perf_counter() - t0
        logger.info(f"Whisper model loaded in {elapsed:.1f}s")

    def __init__(self, model_size: str = "base", device: str = "cpu"):
        self.model_size = model_size
        self.device = device
        self.__class__.load_model(model_size, device)

    @property
    def model(self):
        return self.__class__._model

    @staticmethod
    def _clean_text(text: str) -> str:
        """Remove noise markers and normalize whitespace."""
        text = _NOISE_PATTERN.sub("", text)
        text = " ".join(text.split())   # collapse whitespace
        return text.strip()

    def transcribe(self, audio_path: str) -> List[TranscriptSegment]:
        """
        Transcribe an audio file and return time-stamped segments.

        Args:
            audio_path: Path to a mono 16kHz WAV file.

        Returns:
            List of TranscriptSegment ordered by start time.
        """
        logger.info(f"Starting transcription: {audio_path}")
        t0 = time.perf_counter()

        segments_iter, info = self.model.transcribe(
            audio_path,
            beam_size=5,
            word_timestamps=False,
            vad_filter=True,          # skip long silences
            vad_parameters={"min_silence_duration_ms": 500},
        )

        results: List[TranscriptSegment] = []
        for seg in segments_iter:
            text = self._clean_text(seg.text)
            if len(text) < 2:
                continue
            results.append(
                TranscriptSegment(
                    start=round(seg.start, 3),
                    end=round(seg.end, 3),
                    text=text,
                )
            )

        elapsed = time.perf_counter() - t0
        total_covered = results[-1].end if results else 0.0

        logger.info(
            f"Transcription complete in {elapsed:.1f}s — "
            f"{len(results)} segments covering {total_covered:.1f}s of audio"
        )
        return results

    def get_full_text(self, segments: List[TranscriptSegment]) -> str:
        """
        Concatenate all segment texts into a single string.

        Args:
            segments: List of TranscriptSegment.

        Returns:
            Full transcript as a single string.
        """
        return " ".join(s.text for s in segments)
