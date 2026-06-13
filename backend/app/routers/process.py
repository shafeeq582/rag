"""
Video reprocessing endpoint.
Allows re-running the pipeline for failed videos.
"""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.video import VideoFile

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/videos", tags=["processing"])


@router.post("/{video_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_video(
    video_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """
    Re-enqueue processing for a video that previously failed.
    Only allowed when status == 'failed'.
    """
    result = await db.execute(
        select(VideoFile).where(VideoFile.id == video_id)
    )
    video = result.scalar_one_or_none()

    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video {video_id} not found.",
        )

    if video.status != "failed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Video is in '{video.status}' state. "
                "Only 'failed' videos can be reprocessed."
            ),
        )

    # Reset status and clear error
    video.status = "uploaded"
    video.error_message = None
    await db.commit()

    from app.tasks.pipeline import process_video_task
    task = process_video_task.delay(str(video_id), video.stored_path)

    video.task_id = task.id
    await db.commit()

    logger.info(f"Reprocessing enqueued for video {video_id}, task_id={task.id}")
    return {
        "message": "Reprocessing enqueued.",
        "video_id": str(video_id),
        "task_id": task.id,
    }
