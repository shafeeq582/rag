"""
Pydantic v2 schemas for Chunk endpoints.
"""

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class ChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    video_id: uuid.UUID
    chunk_index: int
    source_type: str
    text: str
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    frame_path: Optional[str] = None
    faiss_index_id: Optional[int] = None
    created_at: datetime
