"""
FastAPI application entry point.
Wires all routers, middleware, startup/shutdown events, and exception handlers.
"""

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import init_db
from app.routers import upload, status as status_router, process, query
from app.services.llm_client import LLMConnectionError, LLMTimeoutError
from app.services.audio_extractor import VideoNotFoundError

# ── Logging ────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── Startup / Shutdown ─────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize resources on startup, clean up on shutdown."""
    logger.info("Starting Multimodal Video RAG API...")

    # Create DB tables (idempotent — Alembic handles production migrations)
    await init_db()
    logger.info("Database ready.")

    # Pre-load embedding model to avoid cold-start latency on first query
    try:
        from app.services.embedder import TextEmbedder
        TextEmbedder.load_model(settings.embedding_model)
    except Exception as exc:
        logger.warning(f"Could not pre-load embedding model: {exc}")

    # Load FAISS index
    try:
        from app.services.embedder import TextEmbedder
        from app.services.vector_store import FAISSVectorStore
        embedder = TextEmbedder(settings.embedding_model)
        _store = FAISSVectorStore(
            dimension=embedder.get_dimension(),
            index_path=settings.faiss_index_path,
        )
        logger.info(f"FAISS index loaded: {_store.index.ntotal} vectors")
    except Exception as exc:
        logger.warning(f"FAISS index load skipped: {exc}")

    logger.info("Application startup complete.")
    yield

    # Shutdown: save FAISS index
    try:
        _store.save()
        logger.info("FAISS index saved on shutdown.")
    except Exception:
        pass
    logger.info("Application shutdown.")


# ── App ────────────────────────────────────────────────────

app = FastAPI(
    title="Multimodal Video RAG Assistant",
    description=(
        "Upload any video and ask questions about it. "
        "Powered by Whisper, BLIP, FAISS, and Ollama/OpenAI."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ───────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],        # restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request timing middleware ──────────────────────────────
@app.middleware("http")
async def log_requests(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    logger.info(
        f"{request.method} {request.url.path} "
        f"→ {response.status_code} ({elapsed_ms}ms)"
    )
    return response


# ── Exception handlers ─────────────────────────────────────
@app.exception_handler(LLMConnectionError)
async def llm_connection_error_handler(request: Request, exc: LLMConnectionError):
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": str(exc)},
    )


@app.exception_handler(LLMTimeoutError)
async def llm_timeout_error_handler(request: Request, exc: LLMTimeoutError):
    return JSONResponse(
        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        content={"detail": str(exc)},
    )


@app.exception_handler(VideoNotFoundError)
async def video_not_found_handler(request: Request, exc: VideoNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )


# ── Routers ────────────────────────────────────────────────
app.include_router(upload.router, prefix="/api")
app.include_router(status_router.router, prefix="/api")
app.include_router(process.router, prefix="/api")
app.include_router(query.router, prefix="/api")


# ── Health check ───────────────────────────────────────────
@app.get("/health", tags=["meta"])
async def health():
    """Returns API health and FAISS index stats."""
    try:
        from app.services.embedder import TextEmbedder
        from app.services.vector_store import FAISSVectorStore
        embedder = TextEmbedder(settings.embedding_model)
        store = FAISSVectorStore(
            dimension=embedder.get_dimension(),
            index_path=settings.faiss_index_path,
        )
        faiss_stats = store.get_stats()
    except Exception:
        faiss_stats = {}

    return {
        "status": "ok",
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "faiss": faiss_stats,
    }
