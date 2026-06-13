"""
RAG Engine — core orchestrator for question answering and video summarization.
Combines retrieval results with LLM generation using structured prompts.
"""

import logging
import re
import time
from dataclasses import dataclass, field
from typing import List, Optional

from app.services.retriever import Retriever
from app.services.llm_client import LLMClient
from app.services.vector_store import SearchResult
from app.services.chunker import TranscriptChunk
from app.schemas.query import SummaryResponse, SourceCitation
from app.utils.time_utils import seconds_to_timestamp

logger = logging.getLogger(__name__)


# ── Prompt Templates ───────────────────────────────────────

QA_SYSTEM_PROMPT = """You are an AI assistant that answers questions about video content.
You have access to transcript excerpts and visual descriptions from the video.

Rules:
- Answer ONLY based on the provided context. Do not use outside knowledge.
- Always cite the timestamp when referencing specific information. Format: [MM:SS] or [HH:MM:SS]
- If the context contains visual information (slides, diagrams), describe what was shown.
- If you cannot find the answer in the context, say exactly: "I couldn't find information about this in the video."
- Be concise but complete. Use bullet points for multi-part answers.
- Mention both what was SAID and what was SHOWN if relevant."""

SUMMARIZATION_PROMPT_TEMPLATE = """Analyze this video transcript and provide a structured summary.

Return your response in this EXACT format (do not add extra sections):

TITLE: [One-line title describing the video content]

MAIN TOPICS:
- [Topic 1]
- [Topic 2]
- [Topic 3]

KEY POINTS:
- [Key insight 1]
- [Key insight 2]
- [Key insight 3]
- [Key insight 4]
- [Key insight 5]

CONCLUSION:
[2-3 sentences summarizing the overall message]

Transcript:
{transcript}"""

MINI_SUMMARY_PROMPT = """Summarize this video segment in 2-3 sentences. Be factual and concise.

Segment:
{text}"""


# ── Response dataclasses ───────────────────────────────────

@dataclass
class RAGResponse:
    answer: str
    retrieved_chunks: List[SearchResult]
    sources: List[SourceCitation]
    confidence: float       # mean retrieval score, 0.0–1.0


# ── Engine ─────────────────────────────────────────────────

class RAGEngine:
    """
    Orchestrates retrieval + LLM generation for the full RAG pipeline.
    Handles Q&A, video summarization, and context-window management.
    """

    MAX_CONTEXT_CHARS = 12000   # ~3000 tokens; safe for most 4k-context models
    WORDS_PER_TOKEN = 0.75      # rough estimate for token counting

    def __init__(self, retriever: Retriever, llm: LLMClient):
        self.retriever = retriever
        self.llm = llm

    # ── Q&A ────────────────────────────────────────────────

    async def answer_question(
        self,
        question: str,
        video_id: str,
        chat_history: Optional[List[dict]] = None,
        top_k: int = 5,
        filter_speaker: Optional[str] = None,
    ) -> RAGResponse:
        """
        Full RAG pipeline: retrieve → build prompt → generate → format response.

        Args:
            question: The user's question.
            video_id: Video to query against.
            chat_history: Previous messages for multi-turn context (last 4 kept).
            top_k: Number of chunks to retrieve.
            filter_speaker: Optional speaker label to filter chunks by.

        Returns:
            RAGResponse with answer, sources, and confidence score.
        """
        # Step 1: Retrieve relevant chunks
        results = self.retriever.retrieve(
            question, video_id, top_k=top_k, filter_speaker=filter_speaker
        )

        if not results:
            return RAGResponse(
                answer="I couldn't find information about this in the video.",
                retrieved_chunks=[],
                sources=[],
                confidence=0.0,
            )

        # Step 2: Build context string (sorted by timestamp)
        sorted_results = sorted(results, key=lambda r: r.start_time)
        context_parts = []
        for r in sorted_results:
            ts = seconds_to_timestamp(r.start_time)
            source_label = "📝" if r.source_type == "transcript" else "🖼"
            context_parts.append(f"[{ts}] {source_label} {r.text}")
        context = "\n\n".join(context_parts)

        # Step 3: Build message list
        messages = [{"role": "system", "content": QA_SYSTEM_PROMPT}]

        # Add last 4 chat history exchanges for conversation memory
        if chat_history:
            messages.extend(chat_history[-8:])   # 4 pairs = 8 messages

        user_content = f"Context from video:\n\n{context}\n\nQuestion: {question}"
        messages.append({"role": "user", "content": user_content})

        # Step 4: Generate answer
        answer = await self.llm.chat(messages, temperature=0.3, max_tokens=1024)

        # Step 5: Build source citations
        sources = [
            SourceCitation(
                start_time=r.start_time,
                end_time=r.end_time,
                timestamp_label=(
                    f"{seconds_to_timestamp(r.start_time)} — "
                    f"{seconds_to_timestamp(r.end_time)}"
                ),
                source_type=r.source_type,
                snippet=r.text[:120].strip() + ("..." if len(r.text) > 120 else ""),
            )
            for r in sorted_results
        ]

        # Step 6: Confidence = mean retrieval score (capped at 1.0)
        confidence = min(
            sum(r.score for r in results) / len(results), 1.0
        )

        return RAGResponse(
            answer=answer,
            retrieved_chunks=results,
            sources=sources,
            confidence=round(confidence, 3),
        )

    # ── Summarization ──────────────────────────────────────

    async def summarize_video(
        self,
        video_id: str,
        transcript_chunks: List[TranscriptChunk],
        progress_callback=None,
    ) -> SummaryResponse:
        """
        Generate a structured summary of the full video transcript.

        For short transcripts (< MAX_CONTEXT_CHARS): single-pass summarization.
        For long transcripts: map-reduce — summarize segments, then merge.

        Args:
            video_id: UUID string (used for logging).
            transcript_chunks: All TranscriptChunk objects for this video.
            progress_callback: Optional async callable(percent: int, stage: str).

        Returns:
            SummaryResponse with title, topics, key points, and conclusion.
        """
        if not transcript_chunks:
            return SummaryResponse(
                title="Empty Video",
                main_topics=[],
                key_points=[],
                conclusion="No transcript content was found for this video.",
                total_duration="0 seconds",
            )

        full_text = " ".join(c.text for c in transcript_chunks)
        total_duration = transcript_chunks[-1].end_time if transcript_chunks else 0.0

        from app.utils.time_utils import format_duration
        duration_str = format_duration(total_duration)

        logger.info(
            f"Summarizing video {video_id}: "
            f"{len(transcript_chunks)} chunks, "
            f"{len(full_text)} chars"
        )

        # Warn if over token budget
        estimated_tokens = len(full_text.split()) * self.WORDS_PER_TOKEN
        if estimated_tokens > 4000:
            logger.warning(
                f"Transcript is ~{estimated_tokens:.0f} tokens — "
                f"using map-reduce summarization."
            )

        if len(full_text) <= self.MAX_CONTEXT_CHARS:
            raw = await self._single_pass_summary(full_text, progress_callback)
        else:
            raw = await self._map_reduce_summary(
                transcript_chunks, progress_callback
            )

        summary = self.parse_summary_response(raw)
        summary.total_duration = duration_str
        return summary

    async def _single_pass_summary(
        self,
        transcript: str,
        progress_callback=None,
    ) -> str:
        if progress_callback:
            await progress_callback(50, "Generating summary...")

        prompt = SUMMARIZATION_PROMPT_TEMPLATE.format(transcript=transcript)
        messages = [{"role": "user", "content": prompt}]
        return await self.llm.chat(messages, temperature=0.2, max_tokens=1024)

    async def _map_reduce_summary(
        self,
        chunks: List[TranscriptChunk],
        progress_callback=None,
    ) -> str:
        """
        Map phase: summarize each ~500-word segment.
        Reduce phase: summarize the combined mini-summaries.
        """
        # Build segments of ~500 words each
        WORDS_PER_SEGMENT = 500
        segments: List[str] = []
        current_words: List[str] = []

        for chunk in chunks:
            current_words.extend(chunk.text.split())
            if len(current_words) >= WORDS_PER_SEGMENT:
                segments.append(" ".join(current_words))
                current_words = []

        if current_words:
            segments.append(" ".join(current_words))

        logger.info(f"Map-reduce: {len(segments)} segments to summarize")

        # Map: summarize each segment
        mini_summaries: List[str] = []
        for i, seg in enumerate(segments):
            if progress_callback:
                pct = int(20 + (i / len(segments)) * 60)
                await progress_callback(pct, f"Summarizing segment {i+1}/{len(segments)}...")

            prompt = MINI_SUMMARY_PROMPT.format(text=seg)
            mini = await self.llm.chat(
                [{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=256,
            )
            mini_summaries.append(mini.strip())

        # Reduce: final summary of mini-summaries
        if progress_callback:
            await progress_callback(85, "Combining summaries...")

        combined = "\n\n".join(
            f"Segment {i+1}: {s}" for i, s in enumerate(mini_summaries)
        )
        final_prompt = SUMMARIZATION_PROMPT_TEMPLATE.format(transcript=combined)
        return await self.llm.chat(
            [{"role": "user", "content": final_prompt}],
            temperature=0.2,
            max_tokens=1024,
        )

    # ── Summary Parser ─────────────────────────────────────

    def parse_summary_response(self, raw_text: str) -> SummaryResponse:
        """
        Parse the structured LLM summary output into a SummaryResponse.
        Falls back gracefully if parsing fails.

        Expected format:
            TITLE: ...
            MAIN TOPICS:
            - ...
            KEY POINTS:
            - ...
            CONCLUSION:
            ...
        """
        try:
            title = self._extract_section(raw_text, r"TITLE:\s*(.+)")
            main_topics = self._extract_bullets(raw_text, "MAIN TOPICS")
            key_points = self._extract_bullets(raw_text, "KEY POINTS")
            conclusion = self._extract_block(raw_text, "CONCLUSION")

            if not title:
                title = "Video Summary"
            if not conclusion:
                conclusion = raw_text[:500]

            return SummaryResponse(
                title=title.strip(),
                main_topics=main_topics or [],
                key_points=key_points or [],
                conclusion=conclusion.strip(),
                total_duration="",   # filled in by caller
            )

        except Exception as exc:
            logger.warning(f"Summary parsing failed: {exc} — using raw fallback.")
            return SummaryResponse(
                title="Video Summary",
                main_topics=[],
                key_points=[],
                conclusion=raw_text[:1000],
                total_duration="",
            )

    @staticmethod
    def _extract_section(text: str, pattern: str) -> str:
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(1).strip() if match else ""

    @staticmethod
    def _extract_bullets(text: str, section_name: str) -> List[str]:
        """Extract bullet points under a named section."""
        pattern = rf"{section_name}:\s*\n((?:\s*[-•*]\s*.+\n?)+)"
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            return []
        block = match.group(1)
        bullets = re.findall(r"[-•*]\s*(.+)", block)
        return [b.strip() for b in bullets if b.strip()]

    @staticmethod
    def _extract_block(text: str, section_name: str) -> str:
        """Extract multi-line text block after a section header."""
        pattern = rf"{section_name}:\s*\n([\s\S]+?)(?:\n[A-Z ]+:|$)"
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
        # Fallback: everything after the header
        idx = text.upper().find(section_name.upper() + ":")
        if idx >= 0:
            return text[idx + len(section_name) + 1:].strip()[:500]
        return ""
