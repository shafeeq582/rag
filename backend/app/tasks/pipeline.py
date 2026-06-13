"""
Celery task pipeline — orchestrates the full video processing workflow.
Each stage updates DB status so the frontend can poll for progress.
"""

import logging
import os
import time
import uuid
from typing import Optional

from celery import Celery
from sqlalchemy import create_engine, update
from sqlalchemy.orm import sessionmaker, Session

from app.config import settings

logger = logging.getLogger(__name__)

# ── Celery app ─────────────────────────────────────────────

celery_app = Celery(
    "videorag",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_track_started=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "tasks.process_video": {"queue": "video"},
        "tasks.delete_video": {"queue": "video"},
    },
)

# ── Sync DB session for Celery (sync engine, not async) ────

def _get_sync_session() -> Session:
    """Create a synchronous SQLAlchemy session for use inside Celery tasks."""
    sync_url = settings.database_url.replace(
        "postgresql+asyncpg://", "postgresql+psycopg2://"
    )
    engine = create_engine(sync_url, pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def _update_video_status(
    db: Session,
    video_id: str,
    status: str,
    error_message: Optional[str] = None,
    duration_seconds: Optional[float] = None,
) -> None:
    """Helper to update VideoFile status in the DB."""
    from app.models.video import VideoFile

    values = {"status": status, "updated_at": __import__("datetime").datetime.utcnow()}
    if error_message is not None:
        values["error_message"] = error_message
    if duration_seconds is not None:
        values["duration_seconds"] = duration_seconds

    db.execute(
        update(VideoFile)
        .where(VideoFile.id == uuid.UUID(video_id))
        .values(**values)
    )
    db.commit()


def _save_chunks_to_db(
    db: Session,
    video_id: str,
    transcript_chunks,
    visual_chunks,
) -> None:
    """Persist TranscriptChunk and VisualChunk lists to the DB as Chunk records."""
    from app.models.chunk import Chunk

    all_chunks = []
    for c in transcript_chunks:
        all_chunks.append(
            Chunk(
                id=uuid.uuid4(),
                video_id=uuid.UUID(video_id),
                chunk_index=c.chunk_index,
                source_type="transcript",
                text=c.text,
                start_time=c.start_time,
                end_time=c.end_time,
                frame_path=None,
            )
        )
    for c in visual_chunks:
        all_chunks.append(
            Chunk(
                id=uuid.uuid4(),
                video_id=uuid.UUID(video_id),
                chunk_index=c.chunk_index,
                source_type="image_caption",
                text=c.text,
                start_time=c.start_time,
                end_time=c.end_time,
                frame_path=c.frame_path,
            )
        )

    db.add_all(all_chunks)
    db.commit()
    logger.info(f"Saved {len(all_chunks)} chunks to DB for video {video_id}")


# ── Main processing task ───────────────────────────────────

@celery_app.task(bind=True, name="tasks.process_video", max_retries=0)
def process_video_task(self, video_id: str, video_path: str):
    """
    Master Celery task — runs the full video processing pipeline.

    Stages:
      1. Audio extraction       →  5%
      2. Transcription          → 20%
      3. Transcript chunking    → 35%
      4. Frame extraction       → 50%
      5. Visual captioning      → 65%
      6. Embedding & indexing   → 80%
      7. Finalizing             → 95%
      8. Complete               → 100%

    On any failure, sets video status to "failed" with the error message.
    """
    db = _get_sync_session()
    t_start = time.perf_counter()

    def progress(percent: int, stage: str):
        self.update_state(
            state="PROGRESS",
            meta={"percent": percent, "stage": stage},
        )
        logger.info(f"[{percent}%] {stage}")

    try:
        # ── Stage 0: Mark as processing ───────────────────
        _update_video_status(db, video_id, "processing")
        progress(2, "Starting pipeline...")

        # ── Stage 1: Audio extraction ─────────────────────
        progress(5, "Extracting audio...")
        from app.services.audio_extractor import AudioExtractor
        extractor = AudioExtractor()
        audio_dir = os.path.join(settings.upload_dir, video_id, "audio")
        os.makedirs(audio_dir, exist_ok=True)
        audio_path = extractor.extract(video_path, audio_dir)
        duration = extractor.get_video_duration(video_path)
        _update_video_status(db, video_id, "processing", duration_seconds=duration)

        # ── Stage 2: Transcription ────────────────────────
        progress(20, "Transcribing speech...")
        from app.services.transcriber import Transcriber
        transcriber = Transcriber(
            model_size=settings.whisper_model, device="cpu"
        )
        segments = transcriber.transcribe(audio_path)

        # Optional diarization
        if settings.enable_diarization and settings.huggingface_token:
            progress(28, "Identifying speakers...")
            from app.services.diarizer import SpeakerDiarizer
            diarizer = SpeakerDiarizer(use_auth_token=settings.huggingface_token)
            speaker_segs = diarizer.diarize(audio_path)
            segments = diarizer.assign_speakers_to_segments(segments, speaker_segs)

        # ── Stage 3: Chunking ─────────────────────────────
        progress(35, "Chunking transcript...")
        from app.services.chunker import Chunker
        chunker = Chunker(
            chunk_duration_seconds=settings.chunk_duration_seconds,
            overlap_seconds=10,
        )
        transcript_chunks = chunker.chunk_transcript(segments, video_id)

        # ── Stage 4: Frame extraction ─────────────────────
        progress(50, "Extracting frames...")
        from app.services.frame_extractor import FrameExtractor
        frame_extractor = FrameExtractor(
            interval_seconds=settings.frame_interval_seconds
        )
        frames = frame_extractor.extract_frames(
            video_path, settings.frames_dir, video_id
        )

        # ── Stage 5: Visual captioning ────────────────────
        progress(65, "Generating visual captions...")
        from app.services.captioner import ImageCaptioner
        captioner = ImageCaptioner(
            interval_seconds=settings.frame_interval_seconds
        )
        captions = captioner.caption_batch(frames)
        visual_chunks = captioner.to_chunks(captions, video_id)

        # ── Stage 6: Save chunks to DB ────────────────────
        progress(75, "Saving content to database...")
        _save_chunks_to_db(db, video_id, transcript_chunks, visual_chunks)

        # ── Stage 6b: Embed & index ───────────────────────
        progress(80, "Building knowledge index...")
        from app.services.embedder import TextEmbedder
        from app.services.vector_store import FAISSVectorStore
        from app.services.retriever import Retriever

        embedder = TextEmbedder(model_name=settings.embedding_model)
        vector_store = FAISSVectorStore(
            dimension=embedder.get_dimension(),
            index_path=settings.faiss_index_path,
        )

        all_chunks = [*transcript_chunks, *visual_chunks]
        if all_chunks:
            texts = [c.text for c in all_chunks]
            embeddings = embedder.embed_batch(texts)
            faiss_ids = vector_store.add_chunks(all_chunks, embeddings, video_id)

            # Update faiss_index_id on DB Chunk records
            from app.models.chunk import Chunk
            for chunk, fid in zip(all_chunks, faiss_ids):
                db.execute(
                    update(Chunk)
                    .where(
                        Chunk.video_id == uuid.UUID(video_id),
                        Chunk.chunk_index == chunk.chunk_index,
                        Chunk.source_type == chunk.source_type,
                    )
                    .values(faiss_index_id=fid)
                )
            db.commit()

        # ── Stage 7: Finalize ─────────────────────────────
        progress(95, "Finalizing...")
        vector_store.save()
        elapsed = time.perf_counter() - t_start
        logger.info(
            f"Pipeline complete for video {video_id} in {elapsed:.1f}s — "
            f"{len(transcript_chunks)} transcript chunks, "
            f"{len(visual_chunks)} visual chunks"
        )

        # ── Stage 8: Done ─────────────────────────────────
        _update_video_status(db, video_id, "completed")
        progress(100, "Ready")

        return {
            "video_id": video_id,
            "transcript_chunks": len(transcript_chunks),
            "visual_chunks": len(visual_chunks),
            "duration_seconds": duration,
            "elapsed_seconds": round(elapsed, 1),
        }

    except Exception as exc:
        logger.exception(f"Pipeline failed for video {video_id}: {exc}")
        try:
            _update_video_status(
                db, video_id, "failed", error_message=str(exc)[:1000]
            )
        except Exception:
            pass
        raise

    finally:
        db.close()


# ── Cleanup task ───────────────────────────────────────────

@celery_app.task(name="tasks.delete_video")
def delete_video_task(video_id: str):
    """
    Remove all resources associated with a deleted video:
    - Frames directory
    - Audio file
    - FAISS vectors
    - DB records (cascade handled by FK constraints)
    """
    logger.info(f"Deleting video resources: {video_id}")
    db = _get_sync_session()

    try:
        # Remove files
        from app.utils.file_utils import delete_video_files
        delete_video_files(settings.upload_dir, settings.frames_dir, video_id)

        # Remove from FAISS
        from app.services.vector_store import FAISSVectorStore
        from app.services.embedder import TextEmbedder
        embedder = TextEmbedder(model_name=settings.embedding_model)
        vector_store = FAISSVectorStore(
            dimension=embedder.get_dimension(),
            index_path=settings.faiss_index_path,
        )
        vector_store.delete_video(video_id)

        # Delete DB record (cascades to chunks, sessions, messages)
        from app.models.video import VideoFile
        db.execute(
            __import__("sqlalchemy").delete(VideoFile)
            .where(VideoFile.id == uuid.UUID(video_id))
        )
        db.commit()
        logger.info(f"Video {video_id} deleted successfully.")

    except Exception as exc:
        logger.error(f"Error deleting video {video_id}: {exc}")
        raise
    finally:
        db.close()
