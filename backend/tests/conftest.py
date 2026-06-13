"""
Shared pytest fixtures for the test suite.
Uses an in-memory SQLite database and overrides FastAPI dependencies.
"""

import asyncio
import uuid
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.database import Base, get_db
from app.main import app

# ── Async test database (SQLite in-memory) ──────────────────

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def test_db():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, expire_on_commit=False, class_=AsyncSession
    )
    async with session_factory() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def client(test_db):
    """AsyncClient with DB dependency overridden to use test DB."""
    async def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


# ── Sample data fixtures ────────────────────────────────────

@pytest.fixture
def sample_transcript_segments():
    from app.services.transcriber import TranscriptSegment
    return [
        TranscriptSegment(start=0.0,   end=10.0,  text="Introduction to machine learning."),
        TranscriptSegment(start=10.0,  end=20.0,  text="Supervised learning uses labeled data."),
        TranscriptSegment(start=20.0,  end=30.0,  text="Neural networks mimic brain structure."),
        TranscriptSegment(start=30.0,  end=40.0,  text="Deep learning uses multiple layers."),
        TranscriptSegment(start=40.0,  end=50.0,  text="Training requires gradient descent."),
    ]


@pytest.fixture
def sample_video_id():
    return str(uuid.uuid4())
