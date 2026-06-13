"""
Tests for FAISSVectorStore and Retriever.
Uses a small in-memory index — no real embeddings needed for store tests.
"""

import os
import tempfile

import numpy as np
import pytest

from app.services.vector_store import FAISSVectorStore, SearchResult
from app.services.chunker import TranscriptChunk


# ── Helpers ────────────────────────────────────────────────

DIM = 384
VIDEO_A = "aaaaaaaa-0000-0000-0000-000000000001"
VIDEO_B = "bbbbbbbb-0000-0000-0000-000000000002"


def _random_unit_vec(dim: int = DIM) -> np.ndarray:
    v = np.random.randn(dim).astype(np.float32)
    return v / np.linalg.norm(v)


def _make_chunks(count: int, video_id: str, start_offset: float = 0.0):
    return [
        TranscriptChunk(
            chunk_index=i,
            video_id=video_id,
            text=f"Transcript chunk {i} for video {video_id} about topic {i}",
            start_time=start_offset + i * 30.0,
            end_time=start_offset + (i + 1) * 30.0,
        )
        for i in range(count)
    ]


@pytest.fixture
def store(tmp_path):
    """Fresh FAISSVectorStore backed by a temp directory."""
    return FAISSVectorStore(dimension=DIM, index_path=str(tmp_path / "faiss"))


@pytest.fixture
def populated_store(store):
    """Store pre-loaded with 5 chunks for VIDEO_A."""
    chunks = _make_chunks(5, VIDEO_A)
    embeddings = np.stack([_random_unit_vec() for _ in range(5)])
    store.add_chunks(chunks, embeddings, VIDEO_A)
    return store, chunks, embeddings


# ── add_chunks ─────────────────────────────────────────────

def test_add_chunks_increases_total(store):
    chunks = _make_chunks(3, VIDEO_A)
    embeddings = np.stack([_random_unit_vec() for _ in range(3)])
    ids = store.add_chunks(chunks, embeddings, VIDEO_A)
    assert store.index.ntotal == 3
    assert len(ids) == 3


def test_add_chunks_mismatched_raises(store):
    chunks = _make_chunks(3, VIDEO_A)
    embeddings = np.stack([_random_unit_vec() for _ in range(2)])
    with pytest.raises(ValueError):
        store.add_chunks(chunks, embeddings, VIDEO_A)


def test_metadata_populated_correctly(populated_store):
    store, chunks, _ = populated_store
    assert len(store.metadata) == 5
    for i, meta in enumerate(store.metadata):
        assert meta["video_id"] == VIDEO_A
        assert meta["chunk_index"] == i
        assert meta["source_type"] == "transcript"


# ── search ─────────────────────────────────────────────────

def test_search_returns_top_k(populated_store):
    store, _, embeddings = populated_store
    query = embeddings[0]  # search with first chunk's own vector — should rank #1
    results = store.search(query, top_k=3, video_id=VIDEO_A)
    assert len(results) <= 3
    assert all(isinstance(r, SearchResult) for r in results)


def test_search_filters_by_video_id(store):
    """Results for VIDEO_A should not include chunks from VIDEO_B."""
    chunks_a = _make_chunks(3, VIDEO_A)
    chunks_b = _make_chunks(3, VIDEO_B)
    embs_a = np.stack([_random_unit_vec() for _ in range(3)])
    embs_b = np.stack([_random_unit_vec() for _ in range(3)])
    store.add_chunks(chunks_a, embs_a, VIDEO_A)
    store.add_chunks(chunks_b, embs_b, VIDEO_B)

    query = embs_a[0]
    results = store.search(query, top_k=10, video_id=VIDEO_A)
    for r in results:
        assert r.video_id == VIDEO_A


def test_search_self_vector_ranks_first(populated_store):
    """A chunk's own embedding should be its top match."""
    store, _, embeddings = populated_store
    for i in range(5):
        results = store.search(embeddings[i], top_k=1, video_id=VIDEO_A)
        if results:
            assert results[0].chunk_index == i


def test_empty_store_returns_empty(store):
    query = _random_unit_vec()
    results = store.search(query, top_k=5)
    assert results == []


# ── keyword search ─────────────────────────────────────────

def test_search_by_keyword_finds_matching_text(populated_store):
    store, _, _ = populated_store
    results = store.search_by_keyword("topic 2", VIDEO_A)
    assert len(results) >= 1
    assert any("topic 2" in r.text.lower() for r in results)


def test_search_by_keyword_sorted_by_time(populated_store):
    store, _, _ = populated_store
    results = store.search_by_keyword("chunk", VIDEO_A)
    times = [r.start_time for r in results]
    assert times == sorted(times)


# ── delete_video ───────────────────────────────────────────

def test_delete_video_removes_vectors(store):
    chunks_a = _make_chunks(3, VIDEO_A)
    chunks_b = _make_chunks(2, VIDEO_B)
    embs_a = np.stack([_random_unit_vec() for _ in range(3)])
    embs_b = np.stack([_random_unit_vec() for _ in range(2)])
    store.add_chunks(chunks_a, embs_a, VIDEO_A)
    store.add_chunks(chunks_b, embs_b, VIDEO_B)

    assert store.index.ntotal == 5
    store.delete_video(VIDEO_A)
    assert store.index.ntotal == 2
    assert all(m["video_id"] == VIDEO_B for m in store.metadata)


# ── persistence ────────────────────────────────────────────

def test_save_and_reload(tmp_path):
    path = str(tmp_path / "persist_test")
    store1 = FAISSVectorStore(dimension=DIM, index_path=path)
    chunks = _make_chunks(3, VIDEO_A)
    embeddings = np.stack([_random_unit_vec() for _ in range(3)])
    store1.add_chunks(chunks, embeddings, VIDEO_A)

    # Load fresh instance from same path
    store2 = FAISSVectorStore(dimension=DIM, index_path=path)
    assert store2.index.ntotal == 3
    assert len(store2.metadata) == 3


# ── stats ──────────────────────────────────────────────────

def test_get_stats(populated_store):
    store, _, _ = populated_store
    stats = store.get_stats()
    assert stats["total_vectors"] == 5
    assert stats["unique_videos"] == 1
    assert "index_size_mb" in stats


# ── Retriever integration ──────────────────────────────────

@pytest.mark.skipif(
    os.environ.get("CI") == "true",
    reason="Requires sentence-transformers model",
)
def test_retriever_finds_relevant_chunk(tmp_path):
    from app.services.embedder import TextEmbedder
    from app.services.retriever import Retriever

    embedder = TextEmbedder()
    store = FAISSVectorStore(dimension=DIM, index_path=str(tmp_path / "ret_test"))
    retriever = Retriever(embedder, store)

    # Index 5 chunks with distinct topics
    topics = [
        "neural networks and deep learning",
        "sorting algorithms and binary search",
        "climate change and global warming",
        "cooking pasta and Italian cuisine",
        "blockchain and cryptocurrency",
    ]
    chunks = [
        TranscriptChunk(
            chunk_index=i, video_id=VIDEO_A,
            text=t, start_time=i * 60.0, end_time=(i + 1) * 60.0,
        )
        for i, t in enumerate(topics)
    ]
    embeddings = embedder.embed_batch(topics)
    store.add_chunks(chunks, embeddings, VIDEO_A)

    # Query should return the neural networks chunk as top result
    results = retriever.retrieve("What is deep learning?", VIDEO_A, top_k=1)
    assert len(results) == 1
    assert "neural" in results[0].text.lower()


def test_timeline_retrieval(populated_store):
    store, _, _ = populated_store
    from app.services.retriever import Retriever

    class FakeEmbedder:
        def embed_text(self, text):
            return _random_unit_vec()

    retriever = Retriever(FakeEmbedder(), store)
    occurrences = retriever.retrieve_for_timeline("topic 0", VIDEO_A)
    assert isinstance(occurrences, list)
    if occurrences:
        assert "timestamp_seconds" in occurrences[0]
        assert "timestamp_formatted" in occurrences[0]
        assert "context_snippet" in occurrences[0]
