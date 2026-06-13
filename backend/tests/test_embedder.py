"""
Tests for TextEmbedder.
Requires sentence-transformers to be installed.
"""

import numpy as np
import pytest
import os


@pytest.mark.skipif(
    os.environ.get("CI") == "true",
    reason="Skipping embedding tests in CI (no model downloaded)",
)
class TestTextEmbedder:
    """Full embedding tests — run locally with models available."""

    @pytest.fixture(autouse=True)
    def embedder(self):
        from app.services.embedder import TextEmbedder
        self.embedder = TextEmbedder(model_name="all-MiniLM-L6-v2")

    def test_embed_text_returns_correct_shape(self):
        vec = self.embedder.embed_text("Hello world")
        assert vec.shape == (384,), f"Expected shape (384,), got {vec.shape}"

    def test_embed_text_returns_float32(self):
        vec = self.embedder.embed_text("Test sentence")
        assert vec.dtype == np.float32

    def test_embed_text_is_normalized(self):
        """L2-normalized vectors should have magnitude ≈ 1.0."""
        vec = self.embedder.embed_text("Normalized vector test")
        norm = np.linalg.norm(vec)
        assert abs(norm - 1.0) < 1e-5, f"Expected unit vector, got norm={norm:.6f}"

    def test_similar_sentences_high_cosine(self):
        """Semantically similar sentences should score > 0.8."""
        v1 = self.embedder.embed_text("The dog runs in the park")
        v2 = self.embedder.embed_text("A dog is running through the park")
        cosine_sim = float(np.dot(v1, v2))   # vectors are normalized
        assert cosine_sim > 0.8, f"Expected >0.8, got {cosine_sim:.4f}"

    def test_dissimilar_sentences_low_cosine(self):
        """Semantically unrelated sentences should score < 0.4."""
        v1 = self.embedder.embed_text("The stock market crashed yesterday")
        v2 = self.embedder.embed_text("The cat sat quietly on the mat")
        cosine_sim = float(np.dot(v1, v2))
        assert cosine_sim < 0.4, f"Expected <0.4, got {cosine_sim:.4f}"

    def test_embed_batch_returns_correct_shape(self):
        texts = ["first sentence", "second sentence", "third sentence"]
        vecs = self.embedder.embed_batch(texts)
        assert vecs.shape == (3, 384)
        assert vecs.dtype == np.float32

    def test_embed_batch_empty_returns_empty(self):
        result = self.embedder.embed_batch([])
        assert result.shape[0] == 0

    def test_get_dimension(self):
        assert self.embedder.get_dimension() == 384

    def test_single_and_batch_agree(self):
        """embed_text and embed_batch should produce identical vectors."""
        text = "Consistency check for embedding methods"
        single = self.embedder.embed_text(text)
        batch = self.embedder.embed_batch([text])[0]
        np.testing.assert_allclose(single, batch, atol=1e-5)
