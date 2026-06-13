"""
File and path management utilities.
"""

import os
import shutil
import logging
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)


def ensure_dir(path: str) -> str:
    """Create directory (and parents) if it doesn't exist. Returns the path."""
    Path(path).mkdir(parents=True, exist_ok=True)
    return path


def get_upload_path(upload_dir: str, video_id: str, filename: str) -> str:
    """
    Build a safe storage path for an uploaded video.
    Structure: {upload_dir}/{video_id}/{filename}
    """
    video_dir = os.path.join(upload_dir, str(video_id))
    ensure_dir(video_dir)
    return os.path.join(video_dir, filename)


def get_audio_path(upload_dir: str, video_id: str) -> str:
    """Path where extracted WAV audio will be stored."""
    audio_dir = os.path.join(upload_dir, str(video_id), "audio")
    ensure_dir(audio_dir)
    return os.path.join(audio_dir, "audio.wav")


def get_frames_dir(frames_dir: str, video_id: str) -> str:
    """Base directory for extracted frames of a video."""
    path = os.path.join(frames_dir, str(video_id), "frames")
    ensure_dir(path)
    return path


def delete_video_files(upload_dir: str, frames_dir: str, video_id: str) -> None:
    """
    Remove all files associated with a video:
    - uploaded video and audio under upload_dir/{video_id}/
    - extracted frames under frames_dir/{video_id}/
    """
    video_upload_dir = os.path.join(upload_dir, str(video_id))
    video_frames_dir = os.path.join(frames_dir, str(video_id))

    for path in [video_upload_dir, video_frames_dir]:
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)
            logger.info(f"Deleted directory: {path}")


def human_readable_size(size_bytes: int) -> str:
    """Convert byte count to human-readable string (e.g. '142.3 MB')."""
    for unit in ("B", "KB", "MB", "GB"):
        if abs(size_bytes) < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} TB"


def safe_filename(name: str) -> str:
    """Sanitize a filename by replacing unsafe characters."""
    keep = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
    cleaned = "".join(c if c in keep else "_" for c in name)
    return cleaned[:255] or "video"
