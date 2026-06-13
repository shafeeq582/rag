"""
Tests for RAGEngine — Q&A pipeline and summary parser.
LLM calls are mocked so no real model is needed.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.rag_engine import RAGEngine, RAGResponse
from app.services.vector_store import SearchResult
from app.services.chunker import TranscriptChunk
from app.schemas.query import SummaryResponse


# ── Fixtures ────────────────────────────────────────────────

VIDEO_ID = "test-video-0000-0000-000000000001"


def make_search_result(idx: int, score: float = 0.85) -> SearchResult:
    return SearchResult(
        faiss_id=idx,
        score=score,
        text=f"Transcript chunk {idx} about deep learning and neural networks.",
        start_time=idx * 60.0,
        end_time=(idx + 1) * 60.0,
        source_type="transcript",
        frame_path=None,
        video_id=VIDEO_ID,
        chunk_index=idx,
    )


def make_transcript_chunks(count: int) -> list:
    return [
        TranscriptChunk(
            chunk_index=i,
            video_id=VIDEO_ID,
            text=f"This is chunk {i} discussing topic number {i} in detail.",
            start_time=i * 60.0,
            end_time=(i + 1) * 60.0,
        )
        for i in range(count)
    ]


@pytest.fixture
def mock_retriever():
    retriever = MagicMock()
    retriever.retrieve.return_value = [make_search_result(i) for i in range(3)]
    retriever.retrieve_for_timeline.return_value = [
        {"timestamp_seconds": 60.0, "timestamp_formatted": "01:00", "context_snippet": "neural networks"}
    ]
    return retriever


@pytest.fixture
def mock_llm():
    llm = AsyncMock()
    llm.chat = AsyncMock(return_value="The video covers deep learning fundamentals.")
    return llm


@pytest.fixture
def engine(mock_retriever, mock_llm):
    return RAGEngine(retriever=mock_retriever, llm=mock_llm)


# ── answer_question ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_answer_question_returns_rag_response(engine):
    response = await engine.answer_question("What is deep learning?", VIDEO_ID)
    assert isinstance(response, RAGResponse)
    assert len(response.answer) > 0
    assert isinstance(response.retrieved_chunks, list)
    assert isinstance(response.sources, list)
    assert 0.0 <= response.confidence <= 1.0


@pytest.mark.asyncio
async def test_answer_question_uses_retriever(engine, mock_retriever):
    await engine.answer_question("What is deep learning?", VIDEO_ID)
    mock_retriever.retrieve.assert_called_once_with(
        "What is deep learning?", VIDEO_ID, top_k=5, filter_speaker=None
    )


@pytest.mark.asyncio
async def test_answer_question_no_results_returns_not_found(engine, mock_retriever):
    mock_retriever.retrieve.return_value = []
    response = await engine.answer_question("Unknown topic", VIDEO_ID)
    assert "couldn't find" in response.answer.lower()
    assert response.confidence == 0.0
    assert response.sources == []


@pytest.mark.asyncio
async def test_answer_question_sources_have_timestamps(engine):
    response = await engine.answer_question("What is deep learning?", VIDEO_ID)
    for source in response.sources:
        assert source.timestamp_label != ""
        assert "—" in source.timestamp_label
        assert source.source_type in ("transcript", "image_caption")


@pytest.mark.asyncio
async def test_answer_question_confidence_is_mean_score(engine):
    response = await engine.answer_question("What is deep learning?", VIDEO_ID)
    # All mock results have score=0.85 → mean=0.85
    assert abs(response.confidence - 0.85) < 0.01


@pytest.mark.asyncio
async def test_answer_with_chat_history(engine, mock_llm):
    history = [
        {"role": "user", "content": "Tell me about the video."},
        {"role": "assistant", "content": "It covers AI topics."},
    ]
    await engine.answer_question("What else?", VIDEO_ID, chat_history=history)
    call_args = mock_llm.chat.call_args
    messages = call_args[0][0]
    # History messages should appear before the final user message
    roles = [m["role"] for m in messages]
    assert "user" in roles
    assert "assistant" in roles


# ── summarize_video ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_summarize_empty_chunks(engine):
    result = await engine.summarize_video(VIDEO_ID, [])
    assert isinstance(result, SummaryResponse)
    assert result.title != ""


@pytest.mark.asyncio
async def test_summarize_returns_summary_response(engine, mock_llm):
    mock_llm.chat = AsyncMock(return_value="""
TITLE: Introduction to Deep Learning

MAIN TOPICS:
- Neural network architectures
- Backpropagation
- Gradient descent

KEY POINTS:
- Deep learning uses layered neural networks
- Training requires labeled data
- GPUs accelerate training significantly
- Transfer learning reduces data requirements
- Overfitting can be mitigated with dropout

CONCLUSION:
Deep learning has transformed AI. Modern applications span vision, NLP, and robotics.
""")
    chunks = make_transcript_chunks(3)
    result = await engine.summarize_video(VIDEO_ID, chunks)
    assert result.title == "Introduction to Deep Learning"
    assert len(result.main_topics) == 3
    assert len(result.key_points) == 5
    assert "Deep learning" in result.conclusion


# ── parse_summary_response ──────────────────────────────────

def test_parse_summary_full_format(engine):
    raw = """TITLE: Machine Learning Basics

MAIN TOPICS:
- Supervised learning
- Unsupervised learning
- Reinforcement learning

KEY POINTS:
- Models learn from data
- Feature engineering is important
- Regularization prevents overfitting
- Cross-validation measures generalization
- Hyperparameter tuning improves performance

CONCLUSION:
Machine learning enables computers to learn without explicit programming.
It has broad applications across many domains.
"""
    result = engine.parse_summary_response(raw)
    assert result.title == "Machine Learning Basics"
    assert len(result.main_topics) == 3
    assert "Supervised learning" in result.main_topics
    assert len(result.key_points) == 5
    assert "Machine learning" in result.conclusion


def test_parse_summary_fallback_on_bad_format(engine):
    raw = "This is just some random text with no structured format at all."
    result = engine.parse_summary_response(raw)
    assert isinstance(result, SummaryResponse)
    assert result.title in ("Video Summary", "")
    assert result.conclusion != ""


def test_parse_summary_partial_format(engine):
    """Parser should not crash if some sections are missing."""
    raw = """TITLE: Partial Summary

KEY POINTS:
- Only key points present
- No main topics section

CONCLUSION:
Short conclusion here.
"""
    result = engine.parse_summary_response(raw)
    assert result.title == "Partial Summary"
    assert len(result.key_points) == 2
    assert result.main_topics == []
