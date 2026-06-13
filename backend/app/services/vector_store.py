"""
FAISS vector store for semantic chunk retrieval.
Manages embedding storage, search, persistence, and per-video deletion.
"""

import logging
import os
import pickle
import tempfile
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Union

import faiss
import numpy as np

from app.services.chunker import TranscriptChunk
from app.services.captioner import VisualChunk

logger = logging.getLogger(__name__)

# Minimum cosine similarity score to include in results (vectors are normalized)
MIN_SCORE_THRESHOLD = 0.2


@dataclass
class SearchResult:
    """A single retrieval result from FAISS search."""
    faiss_id: int
    score: float
    text: str
    start_time: float
    end_time: float
    source_type: str
    frame_path: Optional[str]
    video_id: str
    chunk_index: int


class FAISSVectorStore:
    """
    Flat inner-product FAISS index with a parallel metadata list.

    Since all vectors are L2-normalized, inner product == cosine similarity.
    Metadata list mirrors the FAISS index by integer position.
    Index + metadata are persisted to disk after every write operation.
    """

    INDEX_FILE = "faiss.index"
    META_FILE = "metadata.pkl"

    def __init__(self, dimension: int = 384, index_path: str = "./faiss_index"):
        """
        Args:
            dimension: Embedding vector size. Must match the embedder's output.
            index_path: Directory for persisting index + metadata files.
        """
        self.dimension = dimension
        self.index_path = index_path
        os.makedirs(index_path, exist_ok=True)

        self.index: faiss.IndexFlatIP = faiss.IndexFlatIP(dimension)
        self.metadata: List[Dict] = []

        # Load from disk if files already exist
        if self._files_exist():
            try:
                self.load()
                logger.info(
                    f"FAISS index loaded from {index_path}: "
                    f"{self.index.ntotal} vectors"
                )
            except Exception as exc:
                logger.error(f"Failed to load FAISS index — starting fresh: {exc}")
                self.index = faiss.IndexFlatIP(dimension)
                self.metadata = []
        else:
            logger.info(f"Initialized empty FAISS index (dim={dimension})")

    # ── Write ──────────────────────────────────────────────

    def add_chunks(
        self,
        chunks: List[Union[TranscriptChunk, VisualChunk]],
        embeddings: np.ndarray,
        video_id: str,
    ) -> List[int]:
        """
        Add chunks and their embeddings to the index.

        Args:
            chunks: List of TranscriptChunk or VisualChunk.
            embeddings: float32 array of shape (N, dimension).
            video_id: UUID string — stored in metadata for filtering.

        Returns:
            List of assigned FAISS integer IDs (one per chunk).
        """
        if len(chunks) != embeddings.shape[0]:
            raise ValueError(
                f"Chunks/embeddings mismatch: {len(chunks)} chunks vs "
                f"{embeddings.shape[0]} embeddings"
            )

        if embeddings.dtype != np.float32:
            embeddings = embeddings.astype(np.float32)

        start_id = self.index.ntotal
        self.index.add(embeddings)

        faiss_ids = []
        for i, chunk in enumerate(chunks):
            fid = start_id + i
            self.metadata.append(
                {
                    "faiss_id": fid,
                    "video_id": str(video_id),
                    "chunk_index": chunk.chunk_index,
                    "text": chunk.text,
                    "start_time": chunk.start_time,
                    "end_time": chunk.end_time,
                    "source_type": chunk.source_type,
                    "frame_path": getattr(chunk, "frame_path", None),
                }
            )
            faiss_ids.append(fid)

        self.save()
        logger.info(
            f"Added {len(chunks)} chunks for video {video_id}. "
            f"Total vectors: {self.index.ntotal}"
        )
        return faiss_ids

    # ── Search ─────────────────────────────────────────────

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        video_id: Optional[str] = None,
    ) -> List[SearchResult]:
        """
        Semantic search over the FAISS index.

        Args:
            query_embedding: float32 vector of shape (dimension,) or (1, dimension).
            top_k: Number of results to return after filtering.
            video_id: If provided, restrict results to this video.

        Returns:
            List of SearchResult sorted by score descending.
        """
        if self.index.ntotal == 0:
            return []

        # Ensure shape is (1, dimension)
        vec = query_embedding.reshape(1, -1).astype(np.float32)

        # Fetch 3× top_k to have room for filtering
        fetch_k = min(top_k * 3, self.index.ntotal)
        scores, indices = self.index.search(vec, fetch_k)

        results: List[SearchResult] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self.metadata):
                continue
            if float(score) < MIN_SCORE_THRESHOLD:
                continue

            meta = self.metadata[idx]

            if video_id and meta["video_id"] != str(video_id):
                continue

            results.append(
                SearchResult(
                    faiss_id=int(idx),
                    score=float(score),
                    text=meta["text"],
                    start_time=meta["start_time"],
                    end_time=meta["end_time"],
                    source_type=meta["source_type"],
                    frame_path=meta.get("frame_path"),
                    video_id=meta["video_id"],
                    chunk_index=meta["chunk_index"],
                )
            )

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    def search_by_keyword(
        self,
        keyword: str,
        video_id: str,
    ) -> List[SearchResult]:
        """
        Keyword substring fallback search over metadata text.
        Returns all matching chunks sorted by start_time ascending.

        Args:
            keyword: Case-insensitive substring to search for.
            video_id: Restrict search to this video.
        """
        kw = keyword.lower()
        results: List[SearchResult] = []

        for meta in self.metadata:
            if meta["video_id"] != str(video_id):
                continue
            if kw not in meta["text"].lower():
                continue
            results.append(
                SearchResult(
                    faiss_id=meta["faiss_id"],
                    score=1.0,   # keyword hit — score not meaningful
                    text=meta["text"],
                    start_time=meta["start_time"],
                    end_time=meta["end_time"],
                    source_type=meta["source_type"],
                    frame_path=meta.get("frame_path"),
                    video_id=meta["video_id"],
                    chunk_index=meta["chunk_index"],
                )
            )

        results.sort(key=lambda r: r.start_time)
        return results

    # ── Delete ─────────────────────────────────────────────

    def delete_video(self, video_id: str) -> None:
        """
        Remove all vectors and metadata for a video.

        Because FAISS IndexFlatIP does not support in-place deletion,
        we rebuild the entire index from the remaining metadata.
        Re-embedding is avoided by reconstructing from stored vectors.

        Args:
            video_id: UUID string of the video to remove.
        """
        vid = str(video_id)
        remaining_meta = [m for m in self.metadata if m["video_id"] != vid]
        removed_count = len(self.metadata) - len(remaining_meta)

        if removed_count == 0:
            logger.info(f"No vectors found for video {vid} — nothing to delete.")
            return

        if not remaining_meta:
            self.index = faiss.IndexFlatIP(self.dimension)
            self.metadata = []
        else:
            # Reconstruct vectors for remaining entries from the current index
            remaining_ids = np.array(
                [m["faiss_id"] for m in remaining_meta], dtype=np.int64
            )
            remaining_vecs = np.vstack(
                [self.index.reconstruct(int(fid)) for fid in remaining_ids]
            ).astype(np.float32)

            self.index = faiss.IndexFlatIP(self.dimension)
            self.index.add(remaining_vecs)

            # Re-assign sequential FAISS IDs in metadata
            for new_id, meta in enumerate(remaining_meta):
                meta["faiss_id"] = new_id
            self.metadata = remaining_meta

        self.save()
        logger.info(
            f"Deleted {removed_count} vectors for video {vid}. "
            f"Remaining: {self.index.ntotal}"
        )

    # ── Persistence ────────────────────────────────────────

    def save(self) -> None:
        """
        Atomically persist FAISS index and metadata to disk.
        Uses write-to-temp-then-rename to avoid corruption on crash.
        """
        index_file = os.path.join(self.index_path, self.INDEX_FILE)
        meta_file = os.path.join(self.index_path, self.META_FILE)

        # Write index
        tmp_index = index_file + ".tmp"
        faiss.write_index(self.index, tmp_index)
        os.replace(tmp_index, index_file)

        # Write metadata
        tmp_meta = meta_file + ".tmp"
        with open(tmp_meta, "wb") as f:
            pickle.dump(self.metadata, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp_meta, meta_file)

        logger.debug(
            f"FAISS index saved: {self.index.ntotal} vectors, "
            f"{len(self.metadata)} metadata entries"
        )

    def load(self) -> None:
        """Load FAISS index and metadata from disk."""
        index_file = os.path.join(self.index_path, self.INDEX_FILE)
        meta_file = os.path.join(self.index_path, self.META_FILE)

        self.index = faiss.read_index(index_file)
        with open(meta_file, "rb") as f:
            self.metadata = pickle.load(f)

    def _files_exist(self) -> bool:
        """Return True if both persistence files exist."""
        return all(
            os.path.isfile(os.path.join(self.index_path, f))
            for f in (self.INDEX_FILE, self.META_FILE)
        )

    # ── Stats ──────────────────────────────────────────────

    def get_stats(self) -> Dict:
        """Return summary statistics about the index."""
        index_file = os.path.join(self.index_path, self.INDEX_FILE)
        size_mb = (
            os.path.getsize(index_file) / (1024 * 1024)
            if os.path.isfile(index_file)
            else 0.0
        )
        unique_videos = len({m["video_id"] for m in self.metadata})
        return {
            "total_vectors": self.index.ntotal,
            "unique_videos": unique_videos,
            "index_size_mb": round(size_mb, 2),
        }
