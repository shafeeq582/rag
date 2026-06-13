"""
Text embedding service using sentence-transformers.
Produces normalized float32 vectors for cosine similarity search via FAISS.
"""

import logging
import time
from typing import List

import numpy as np

logger = logging.getLogger(__name__)


class TextEmbedder:
    """
    Wraps SentenceTransformer with a class-level model cache.
    All vectors are L2-normalized so FAISS inner product = cosine similarity.
    """

    _model = None
    _model_name: str = ""
    _dimension: int = 384   # default for all-MiniLM-L6-v2

    @classmethod
    def load_model(cls, model_name: str = "all-MiniLM-L6-v2") -> None:
        """
        Load (or reuse) the SentenceTransformer model.

        Args:
            model_name: HuggingFace model identifier.
                        Default: all-MiniLM-L6-v2 (384-dim, fast, accurate).
        """
        if cls._model is not None and cls._model_name == model_name:
            logger.debug(f"Reusing cached embedding model: {model_name}")
            return

        from sentence_transformers import SentenceTransformer

        logger.info(f"Loading embedding model: {model_name}")
        t0 = time.perf_counter()
        cls._model = SentenceTransformer(model_name)
        cls._model_name = model_name
        cls._dimension = cls._model.get_sentence_embedding_dimension()
        elapsed = time.perf_counter() - t0
        logger.info(
            f"Embedding model loaded in {elapsed:.1f}s — "
            f"dimension={cls._dimension}"
        )

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.__class__.load_model(model_name)

    @property
    def model(self):
        return self.__class__._model

    def embed_text(self, text: str) -> np.ndarray:
        """
        Embed a single string into a normalized float32 vector.

        Args:
            text: Input string.

        Returns:
            numpy float32 array of shape (dimension,), L2-normalized.
        """
        vec = self.model.encode(
            text,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vec.astype(np.float32)

    def embed_batch(
        self,
        texts: List[str],
        batch_size: int = 64,
    ) -> np.ndarray:
        """
        Embed a list of strings in one batched call.

        Args:
            texts: List of input strings.
            batch_size: Encoding batch size (tune for available RAM/VRAM).

        Returns:
            numpy float32 array of shape (N, dimension), each row L2-normalized.
        """
        if not texts:
            return np.empty((0, self.__class__._dimension), dtype=np.float32)

        logger.info(f"Embedding {len(texts)} texts (batch_size={batch_size})")
        t0 = time.perf_counter()

        vectors = self.model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=len(texts) > 50,
            normalize_embeddings=True,
        )

        result = vectors.astype(np.float32)
        elapsed = time.perf_counter() - t0
        logger.info(
            f"Embedding complete: {len(texts)} texts → "
            f"shape={result.shape} in {elapsed:.1f}s"
        )
        return result

    def get_dimension(self) -> int:
        """Return the embedding vector dimension."""
        return self.__class__._dimension
