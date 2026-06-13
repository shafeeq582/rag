"""
Pydantic v2 schemas for VideoFile endpoints.
"""

import uuid
from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, ConfigDict


class VideoCreate(BaseModel):
    original_name: str
    file_size_bytes: Optional[int] = None


class VideoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_name: str
    file_size_bytes: Optional[int] = None
    duration_seconds: Optional[float] = None
    status: str
    error_message: Optional[str] = None
    task_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class VideoDetailResponse(VideoResponse):
    """VideoResponse with chunk summary stats."""
    total_chunks: int = 0
    transcript_chunks: int = 0
    visual_chunks: int = 0
