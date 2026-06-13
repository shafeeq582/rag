"""
Video upload endpoint.
Validates, stores the file, creates a DB record, and enqueues processing.
"""

import logging
import os
import uuid
from typing import Annotated

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.video import VideoFile
from app.schemas.video import VideoResponse
from app.utils.file_utils import ensure_dir, safe_filename

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/videos", tags=["upload"])

ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mkv", ".mov", ".webm"}


@router.post("/upload", response_model=VideoResponse, status_code=status.HTTP_201_CREATED)
async def upload_video(
    file: Annotated[UploadFile, File(description="Video file (mp4/avi/mkv/mov/webm)")],
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a video file for processing.

    - Validates file extension and size.
    - Saves to UPLOAD_DIR/{video_id}/{filename}.
    - Creates a VideoFile DB record.
    - Enqueues the Celery processing task.
    - Returns the video record with task_id for progress polling.
    """
    # ── Validate extension ────────────────────────────────
    original_name = file.filename or "video"
    ext = os.path.splitext(original_name)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    # ── Validate size ─────────────────────────────────────
    # Read file into memory first to get size (UploadFile may not have .size)
    content = await file.read()
    file_size = len(content)

    if file_size > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"File size {file_size / (1024*1024):.1f} MB exceeds "
                f"limit of {settings.max_upload_size_mb} MB."
            ),
        )

    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    # ── Save to disk ──────────────────────────────────────
    video_id = uuid.uuid4()
    safe_name = safe_filename(original_name)
    video_dir = os.path.join(settings.upload_dir, str(video_id))
    ensure_dir(video_dir)
    stored_path = os.path.join(video_dir, safe_name)

    async with aiofiles.open(stored_path, "wb") as f:
        await f.write(content)

    logger.info(
        f"Video uploaded: {original_name} → {stored_path} "
        f"({file_size / (1024*1024):.1f} MB)"
    )

    # ── Create DB record ──────────────────────────────────
    video = VideoFile(
        id=video_id,
        original_name=original_name,
        stored_path=stored_path,
        file_size_bytes=file_size,
        status="uploaded",
    )
    db.add(video)
    await db.flush()   # get the ID before enqueueing

    # ── Enqueue processing task ───────────────────────────
    from app.tasks.pipeline import process_video_task
    task = process_video_task.delay(str(video_id), stored_path)

    video.task_id = task.id
    await db.commit()
    await db.refresh(video)

    logger.info(f"Enqueued process_video_task: task_id={task.id} video_id={video_id}")
    return video
