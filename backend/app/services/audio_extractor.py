"""
Audio extraction from video files using FFmpeg subprocess calls.
Produces mono 16kHz WAV files optimized for Whisper STT.
"""

import json
import logging
import os
import subprocess
import time
from pathlib import Path

logger = logging.getLogger(__name__)


class AudioExtractionError(Exception):
    """Raised when FFmpeg fails to extract audio."""
    pass


class VideoNotFoundError(Exception):
    """Raised when the input video file does not exist."""
    pass


class AudioExtractor:
    """
    Extracts audio tracks from video files via FFmpeg.
    Produces mono 16kHz WAV files suitable for Whisper transcription.
    """

    def extract(self, video_path: str, output_dir: str) -> str:
        """
        Extract audio from a video file.

        Args:
            video_path: Absolute path to the input video.
            output_dir: Directory where the WAV file will be saved.

        Returns:
            Path to the extracted WAV file.

        Raises:
            VideoNotFoundError: If video_path does not exist.
            AudioExtractionError: If FFmpeg fails.
        """
        if not os.path.isfile(video_path):
            raise VideoNotFoundError(f"Video file not found: {video_path}")

        os.makedirs(output_dir, exist_ok=True)

        video_stem = Path(video_path).stem
        output_path = os.path.join(output_dir, f"{video_stem}.wav")

        cmd = [
            "ffmpeg",
            "-i", video_path,
            "-ac", "1",         # mono channel
            "-ar", "16000",     # 16kHz sample rate (Whisper requirement)
            "-vn",              # no video stream
            output_path,
            "-y",               # overwrite if exists
        ]

        logger.info(f"Extracting audio: {video_path} → {output_path}")
        t0 = time.perf_counter()

        try:
            result = subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as e:
            raise AudioExtractionError(
                f"FFmpeg audio extraction failed.\n"
                f"Command: {' '.join(cmd)}\n"
                f"Stderr: {e.stderr}"
            ) from e

        elapsed = time.perf_counter() - t0

        if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
            raise AudioExtractionError(
                f"FFmpeg ran successfully but output file is missing or empty: {output_path}"
            )

        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        logger.info(
            f"Audio extracted in {elapsed:.1f}s — "
            f"output: {output_path} ({size_mb:.1f} MB)"
        )
        return output_path

    def get_video_duration(self, video_path: str) -> float:
        """
        Query the duration of a video file using ffprobe.

        Args:
            video_path: Path to the video file.

        Returns:
            Duration in seconds as a float.

        Raises:
            VideoNotFoundError: If the file does not exist.
            AudioExtractionError: If ffprobe fails or cannot parse output.
        """
        if not os.path.isfile(video_path):
            raise VideoNotFoundError(f"Video file not found: {video_path}")

        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            video_path,
        ]

        try:
            result = subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as e:
            raise AudioExtractionError(
                f"ffprobe failed for {video_path}.\nStderr: {e.stderr}"
            ) from e

        try:
            info = json.loads(result.stdout)
            duration = float(info["format"]["duration"])
            logger.debug(f"Video duration: {duration:.2f}s — {video_path}")
            return duration
        except (KeyError, ValueError, json.JSONDecodeError) as e:
            raise AudioExtractionError(
                f"Could not parse ffprobe output for {video_path}: {e}"
            ) from e
