"""
Frame extraction from video files using FFmpeg.
Produces JPEG frames at regular intervals for visual captioning.
"""

import logging
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List

logger = logging.getLogger(__name__)


@dataclass
class FrameInfo:
    """Metadata for a single extracted video frame."""
    frame_index: int
    timestamp_seconds: float
    file_path: str
    video_id: str


class FrameExtractor:
    """
    Extracts frames from video at regular time intervals using FFmpeg.
    """

    def __init__(self, interval_seconds: int = 5, output_format: str = "jpg"):
        """
        Args:
            interval_seconds: Extract one frame every N seconds.
            output_format: Output image format — "jpg" or "png".
        """
        self.interval_seconds = interval_seconds
        self.output_format = output_format.lower().strip(".")

    def extract_frames(
        self,
        video_path: str,
        output_dir: str,
        video_id: str,
    ) -> List[FrameInfo]:
        """
        Extract frames from a video file at fixed time intervals.

        Steps:
        1. Create output directory for this video's frames.
        2. Run FFmpeg with fps=1/interval filter.
        3. Enumerate output files, calculate timestamps.
        4. Return FrameInfo list sorted by frame index.

        Args:
            video_path: Absolute path to the input video.
            output_dir: Base directory — frames saved under {output_dir}/{video_id}/frames/
            video_id: UUID string (used to namespace the frame directory).

        Returns:
            List of FrameInfo ordered by frame index.
        """
        if not os.path.isfile(video_path):
            raise FileNotFoundError(f"Video not found: {video_path}")

        frames_dir = os.path.join(output_dir, str(video_id), "frames")
        os.makedirs(frames_dir, exist_ok=True)

        output_pattern = os.path.join(frames_dir, f"frame_%06d.{self.output_format}")

        cmd = [
            "ffmpeg",
            "-i", video_path,
            "-vf", f"fps=1/{self.interval_seconds}",
            "-frame_pts", "1",
            output_pattern,
            "-y",
        ]

        logger.info(
            f"Extracting frames from {video_path} "
            f"every {self.interval_seconds}s → {frames_dir}"
        )
        t0 = time.perf_counter()

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            raise RuntimeError(
                f"FFmpeg frame extraction failed.\n"
                f"Command: {' '.join(cmd)}\nStderr: {e.stderr}"
            ) from e

        elapsed = time.perf_counter() - t0

        # Enumerate output files sorted by name
        frame_files = sorted(
            f for f in os.listdir(frames_dir)
            if f.startswith("frame_") and f.endswith(f".{self.output_format}")
        )

        if not frame_files:
            logger.warning(
                f"No frames extracted for video {video_id}. "
                "Video may be shorter than interval_seconds."
            )
            return []

        frames: List[FrameInfo] = []
        for idx, filename in enumerate(frame_files):
            timestamp = idx * self.interval_seconds
            frames.append(
                FrameInfo(
                    frame_index=idx,
                    timestamp_seconds=float(timestamp),
                    file_path=os.path.join(frames_dir, filename),
                    video_id=video_id,
                )
            )

        total_size_mb = sum(
            os.path.getsize(f.file_path) for f in frames
        ) / (1024 * 1024)

        logger.info(
            f"Frame extraction complete in {elapsed:.1f}s — "
            f"{len(frames)} frames, {total_size_mb:.1f} MB total"
        )
        return frames

    def extract_keyframes(
        self,
        video_path: str,
        output_dir: str,
        video_id: str,
    ) -> List[FrameInfo]:
        """
        Extract scene-change keyframes using FFmpeg scene detection filter.
        Best for slide-based or presentation videos where content changes abruptly.

        Uses threshold 0.3 — lower = more sensitive, higher = fewer frames.

        TODO: implement full keyframe timestamp parsing from ffprobe pts data.
        Currently falls back to regular extraction for safety.
        """
        logger.info(
            "extract_keyframes: scene detection not fully implemented; "
            "falling back to regular interval extraction."
        )
        return self.extract_frames(video_path, output_dir, video_id)

    def cleanup_frames(self, video_id: str, output_dir: str) -> None:
        """
        Delete all extracted frames for a video.

        Args:
            video_id: UUID string of the video.
            output_dir: Base frames directory (same as passed to extract_frames).
        """
        frames_dir = os.path.join(output_dir, str(video_id))
        if os.path.exists(frames_dir):
            shutil.rmtree(frames_dir, ignore_errors=True)
            logger.info(f"Deleted frames directory: {frames_dir}")
        else:
            logger.debug(f"No frames directory found to clean: {frames_dir}")
