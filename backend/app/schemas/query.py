"""
Pydantic v2 schemas for query, summary, and timeline-search endpoints.
"""

import uuid
from typing import Optional, List, Any

from pydantic import BaseModel, Field

from app.schemas.chunk import ChunkResponse


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[uuid.UUID] = None
    top_k: int = Field(default=5, ge=1, le=20)
    filter_speaker: Optional[str] = None


class SourceCitation(BaseModel):
    start_time: float
    end_time: float
    timestamp_label: str          # e.g. "03:22 — 04:10"
    source_type: str              # "transcript" | "image_caption"
    snippet: str                  # first ~100 chars of chunk text


class QueryResponse(BaseModel):
    answer: str
    retrieved_chunks: List[ChunkResponse]
    sources: List[SourceCitation]
    session_id: uuid.UUID
    processing_time_ms: int
    confidence: float = Field(ge=0.0, le=1.0)


class SummaryResponse(BaseModel):
    title: str
    main_topics: List[str]
    key_points: List[str]
    conclusion: str
    total_duration: str           # e.g. "1 hour 12 minutes"


class TimelineOccurrence(BaseModel):
    timestamp_seconds: float
    timestamp_formatted: str      # "MM:SS" or "HH:MM:SS"
    context: str                  # surrounding text snippet


class TimelineSearchRequest(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=200)


class TimelineSearchResponse(BaseModel):
    query: str
    occurrences: List[TimelineOccurrence]
    total_found: int
