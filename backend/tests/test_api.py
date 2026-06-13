"""
Integration tests for FastAPI endpoints.
Uses in-memory SQLite and mocked Celery/LLM.
"""

import uuid
import io
import pytest
from unittest.mock import patch, MagicMock, AsyncMock


# ── Health ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_endpoint(client):
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


# ── Upload ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_upload_invalid_extension(client):
    """Files with non-video extensions should be rejected."""
    fake_file = io.BytesIO(b"fake content")
    response = await client.post(
        "/api/videos/upload",
        files={"file": ("document.pdf", fake_file, "application/pdf")},
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


@pytest.mark.asyncio
async def test_upload_empty_file(client):
    empty_file = io.BytesIO(b"")
    response = await client.post(
        "/api/videos/upload",
        files={"file": ("video.mp4", empty_file, "video/mp4")},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
@patch("app.routers.upload.process_video_task")
async def test_upload_valid_file(mock_task, client, tmp_path):
    """A valid video file should be accepted and return a video_id."""
    mock_result = MagicMock()
    mock_result.id = str(uuid.uuid4())
    mock_task.delay.return_value = mock_result

    # Patch file saving to avoid needing a real upload dir
    with patch("app.routers.upload.settings") as mock_settings:
        mock_settings.upload_dir = str(tmp_path)
        mock_settings.max_upload_size_bytes = 500 * 1024 * 1024
        mock_settings.max_upload_size_mb = 500

        fake_video = io.BytesIO(b"fake mp4 content bytes")
        response = await client.post(
            "/api/videos/upload",
            files={"file": ("lecture.mp4", fake_video, "video/mp4")},
        )

    assert response.status_code == 201
    data = response.json()
    assert "id" in data
    assert data["status"] == "uploaded"


# ── Status ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_status_not_found(client):
    fake_id = uuid.uuid4()
    response = await client.get(f"/api/videos/{fake_id}/status")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_videos_empty(client):
    response = await client.get("/api/videos/")
    assert response.status_code == 200
    assert response.json() == []


# ── Query (requires completed video) ───────────────────────

@pytest.mark.asyncio
async def test_query_video_not_found(client):
    fake_id = uuid.uuid4()
    response = await client.post(
        f"/api/videos/{fake_id}/query",
        json={"question": "What is this about?"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_query_video_not_completed(client, test_db):
    """Querying a video that hasn't finished processing should return 422."""
    from app.models.video import VideoFile
    video = VideoFile(
        id=uuid.uuid4(),
        original_name="test.mp4",
        stored_path="/tmp/test.mp4",
        status="processing",
    )
    test_db.add(video)
    await test_db.commit()

    response = await client.post(
        f"/api/videos/{video.id}/query",
        json={"question": "What is this about?"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
@patch("app.routers.query._get_rag_engine")
async def test_query_completed_video(mock_engine_factory, client, test_db):
    """A completed video should return a query response."""
    from app.models.video import VideoFile
    from app.services.rag_engine import RAGResponse

    video = VideoFile(
        id=uuid.uuid4(),
        original_name="test.mp4",
        stored_path="/tmp/test.mp4",
        status="completed",
    )
    test_db.add(video)
    await test_db.commit()

    mock_engine = MagicMock()
    mock_engine.answer_question = AsyncMock(
        return_value=RAGResponse(
            answer="This video is about machine learning.",
            retrieved_chunks=[],
            sources=[],
            confidence=0.8,
        )
    )
    mock_engine_factory.return_value = mock_engine

    response = await client.post(
        f"/api/videos/{video.id}/query",
        json={"question": "What is this about?", "top_k": 3},
    )
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert "session_id" in data
    assert "processing_time_ms" in data


# ── Summarize ───────────────────────────────────────────────

@pytest.mark.asyncio
@patch("app.routers.query._get_rag_engine")
async def test_summarize_video(mock_engine_factory, client, test_db):
    from app.models.video import VideoFile
    from app.models.chunk import Chunk
    from app.schemas.query import SummaryResponse

    video = VideoFile(
        id=uuid.uuid4(),
        original_name="lecture.mp4",
        stored_path="/tmp/lecture.mp4",
        status="completed",
    )
    test_db.add(video)
    await test_db.flush()

    chunk = Chunk(
        id=uuid.uuid4(),
        video_id=video.id,
        chunk_index=0,
        source_type="transcript",
        text="This lecture covers deep learning fundamentals.",
        start_time=0.0,
        end_time=60.0,
    )
    test_db.add(chunk)
    await test_db.commit()

    mock_engine = MagicMock()
    mock_engine.summarize_video = AsyncMock(
        return_value=SummaryResponse(
            title="Deep Learning Lecture",
            main_topics=["Neural Networks", "Backpropagation"],
            key_points=["Key point 1", "Key point 2"],
            conclusion="A comprehensive overview.",
            total_duration="1 minute",
        )
    )
    mock_engine_factory.return_value = mock_engine

    response = await client.post(f"/api/videos/{video.id}/summarize")
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Deep Learning Lecture"
    assert len(data["main_topics"]) == 2
