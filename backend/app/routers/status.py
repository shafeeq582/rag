"""
Video status and listing endpoints.
"""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.video import VideoFile
from app.models.chunk import Chunk
from app.schemas.video import VideoResponse, VideoDetailResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/videos", tags=["status"])


@router.get("/", response_model=list[VideoResponse])
async def list_videos(
    db: AsyncSession = Depends(get_db),
    skip: int = 0,
    limit: int = 50,
):
    """List all uploaded videos, newest first."""
    result = await db.execute(
        select(VideoFile)
        .order_by(VideoFile.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


@router.get("/{video_id}/status")
async def get_video_status(
    video_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """
    Get current processing status for a video.
    Merges DB status with live Celery task progress when available.
    """
    video = await _get_video_or_404(db, video_id)

    response = {
        "video_id": str(video_id),
        "status": video.status,
        "error_message": video.error_message,
        "duration_seconds": video.duration_seconds,
        "percent": 0,
        "stage": "",
    }

    # If we have a task_id, enrich with live Celery progress
    if video.task_id:
        try:
            from app.tasks.pipeline import celery_app
            task_result = celery_app.AsyncResult(video.task_id)

            if task_result.state == "PROGRESS" and task_result.info:
                response["percent"] = task_result.info.get("percent", 0)
                response["stage"] = task_result.info.get("stage", "")
            elif task_result.state == "SUCCESS":
                response["percent"] = 100
                response["stage"] = "Ready"
            elif task_result.state == "FAILURE":
                response["percent"] = 0
                response["stage"] = "Failed"
        except Exception as exc:
            logger.warning(f"Could not fetch Celery task state: {exc}")

    # Fallback percentages based on DB status
    if response["percent"] == 0:
        status_pct = {
            "uploaded": 0,
            "processing": 50,
            "completed": 100,
            "failed": 0,
        }
        response["percent"] = status_pct.get(video.status, 0)

    return response


@router.get("/{video_id}", response_model=VideoDetailResponse)
async def get_video_detail(
    video_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get full video details including chunk counts."""
    video = await _get_video_or_404(db, video_id)

    # Count chunks by type
    total_result = await db.execute(
        select(func.count()).where(Chunk.video_id == video_id)
    )
    transcript_result = await db.execute(
        select(func.count()).where(
            Chunk.video_id == video_id, Chunk.source_type == "transcript"
        )
    )
    visual_result = await db.execute(
        select(func.count()).where(
            Chunk.video_id == video_id, Chunk.source_type == "image_caption"
        )
    )

    detail = VideoDetailResponse.model_validate(video)
    detail.total_chunks = total_result.scalar() or 0
    detail.transcript_chunks = transcript_result.scalar() or 0
    detail.visual_chunks = visual_result.scalar() or 0
    return detail


@router.delete("/{video_id}", status_code=status.HTTP_202_ACCEPTED)
async def delete_video(
    video_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """
    Enqueue deletion of a video and all associated data.
    Returns 202 Accepted — deletion happens asynchronously.
    """
    await _get_video_or_404(db, video_id)

    from app.tasks.pipeline import delete_video_task
    task = delete_video_task.delay(str(video_id))

    logger.info(f"Enqueued delete_video_task for {video_id}, task_id={task.id}")
    return {"message": "Deletion enqueued.", "task_id": task.id}


# ── Helper ─────────────────────────────────────────────────

async def _get_video_or_404(db: AsyncSession, video_id: uuid.UUID) -> VideoFile:
    result = await db.execute(
        select(VideoFile).where(VideoFile.id == video_id)
    )
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video {video_id} not found.",
        )
    return video
