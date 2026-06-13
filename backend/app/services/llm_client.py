"""
LLM client supporting Ollama (local) and OpenAI API.
Handles both standard and streaming chat completions.
"""

import asyncio
import logging
import time
from typing import AsyncGenerator, List

import httpx

logger = logging.getLogger(__name__)


class LLMTimeoutError(Exception):
    """Raised when LLM response exceeds the timeout threshold."""
    pass


class LLMConnectionError(Exception):
    """Raised when the LLM endpoint is unreachable."""
    pass


class LLMClient:
    """
    Unified chat interface for Ollama (local) and OpenAI.
    Provider is selected via the 'provider' constructor argument.
    """

    OLLAMA_TIMEOUT_SECONDS = 120

    def __init__(self, provider: str = "ollama", model: str = "llama3"):
        """
        Args:
            provider: "ollama" or "openai".
            model: Model identifier (e.g. "llama3", "gpt-4o-mini").
        """
        if provider not in ("ollama", "openai"):
            raise ValueError(f"Unknown provider '{provider}'. Use 'ollama' or 'openai'.")

        self.provider = provider
        self.model = model

        from app.config import settings
        self.ollama_base_url = settings.ollama_base_url.rstrip("/")
        self.openai_api_key = settings.openai_api_key

        logger.info(f"LLMClient initialized: provider={provider} model={model}")

    # ── Standard (non-streaming) ────────────────────────────

    async def chat(
        self,
        messages: List[dict],
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> str:
        """
        Send a list of messages to the LLM and return the full response string.

        Args:
            messages: List of {"role": "user"|"assistant"|"system", "content": "..."}.
            temperature: Sampling temperature (lower = more deterministic).
            max_tokens: Maximum tokens in the response.

        Returns:
            Response text as a string.

        Raises:
            LLMTimeoutError: If the request exceeds OLLAMA_TIMEOUT_SECONDS.
            LLMConnectionError: If the endpoint is unreachable.
        """
        prompt_len = sum(len(m.get("content", "")) for m in messages)
        logger.info(
            f"LLM chat | provider={self.provider} model={self.model} "
            f"messages={len(messages)} prompt_chars≈{prompt_len}"
        )
        t0 = time.perf_counter()

        if self.provider == "ollama":
            result = await self._ollama_chat(messages, temperature, max_tokens)
        else:
            result = await self._openai_chat(messages, temperature, max_tokens)

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        logger.info(
            f"LLM response | {elapsed_ms}ms | "
            f"response_chars={len(result)}"
        )
        return result

    async def _ollama_chat(
        self,
        messages: List[dict],
        temperature: float,
        max_tokens: int,
    ) -> str:
        url = f"{self.ollama_base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.OLLAMA_TIMEOUT_SECONDS
            ) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                return data["message"]["content"]

        except httpx.TimeoutException as e:
            raise LLMTimeoutError(
                f"Ollama request timed out after {self.OLLAMA_TIMEOUT_SECONDS}s. "
                f"Try a smaller model or increase timeout."
            ) from e
        except httpx.ConnectError as e:
            raise LLMConnectionError(
                f"Cannot connect to Ollama at {self.ollama_base_url}. "
                f"Is Ollama running? Try: ollama serve"
            ) from e
        except httpx.HTTPStatusError as e:
            raise LLMConnectionError(
                f"Ollama returned HTTP {e.response.status_code}: {e.response.text}"
            ) from e

    async def _openai_chat(
        self,
        messages: List[dict],
        temperature: float,
        max_tokens: int,
    ) -> str:
        try:
            from openai import AsyncOpenAI
        except ImportError:
            raise LLMConnectionError("openai package is not installed.")

        if not self.openai_api_key:
            raise LLMConnectionError(
                "OPENAI_API_KEY is not set. Add it to your .env file."
            )

        client = AsyncOpenAI(api_key=self.openai_api_key)
        try:
            response = await client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            raise LLMConnectionError(f"OpenAI API error: {e}") from e

    # ── Streaming ──────────────────────────────────────────

    async def stream_chat(
        self,
        messages: List[dict],
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> AsyncGenerator[str, None]:
        """
        Stream response tokens as they are generated.
        Yields string chunks suitable for Server-Sent Events.

        Args:
            messages: Chat message list.
            temperature: Sampling temperature.
            max_tokens: Max tokens to generate.

        Yields:
            String token chunks.
        """
        if self.provider == "ollama":
            async for chunk in self._ollama_stream(messages, temperature, max_tokens):
                yield chunk
        else:
            async for chunk in self._openai_stream(messages, temperature, max_tokens):
                yield chunk

    async def _ollama_stream(
        self,
        messages: List[dict],
        temperature: float,
        max_tokens: int,
    ) -> AsyncGenerator[str, None]:
        import json

        url = f"{self.ollama_base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.OLLAMA_TIMEOUT_SECONDS
            ) as client:
                async with client.stream("POST", url, json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            data = json.loads(line)
                            content = data.get("message", {}).get("content", "")
                            if content:
                                yield content
                            if data.get("done"):
                                break
                        except json.JSONDecodeError:
                            continue
        except httpx.ConnectError as e:
            raise LLMConnectionError(
                f"Cannot connect to Ollama at {self.ollama_base_url}."
            ) from e

    async def _openai_stream(
        self,
        messages: List[dict],
        temperature: float,
        max_tokens: int,
    ) -> AsyncGenerator[str, None]:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self.openai_api_key)
        stream = await client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
