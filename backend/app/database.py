"""
Async SQLAlchemy engine, session factory, and FastAPI dependency.
Uses asyncpg driver for PostgreSQL.
"""

import logging
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models."""
    pass


# Create async engine
engine = create_async_engine(
    settings.database_url,
    echo=False,          # set True for SQL query logging in dev
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,  # verify connections before use
)

# Session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def get_db() -> AsyncSession:
    """
    FastAPI dependency that provides an async DB session.
    Usage:
        @router.get("/")
        async def handler(db: AsyncSession = Depends(get_db)):
            ...
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """
    Create all tables defined in models.
    Called at application startup.
    In production, prefer Alembic migrations instead.
    """
    async with engine.begin() as conn:
        # Import all models to register them with Base.metadata
        from app.models import video, chunk, session  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables initialized.")
