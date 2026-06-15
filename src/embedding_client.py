"""
Embedding client using BGE-M3 via Ollama for semantic similarity.
Used for test name matching, medicine matching, and duplicate detection.
"""

import os
import logging
import numpy as np

logger = logging.getLogger("medical_pipeline")

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
EMBEDDING_MODEL = "bge-m3"


class EmbeddingClient:
    """Generate embeddings using BGE-M3 via Ollama."""

    def __init__(self):
        self._available = None
        self._client = None

    def _ensure_client(self):
        """Lazy-init the Ollama client."""
        if self._client is None:
            try:
                import ollama
                self._client = ollama.Client(host=OLLAMA_BASE_URL)
                # Test connectivity
                self._client.list()
                self._available = True
                logger.info(f"Ollama connected at {OLLAMA_BASE_URL}, model: {EMBEDDING_MODEL}")
            except Exception as e:
                logger.warning(
                    f"Ollama not available ({e}). "
                    "Embedding-based features will use fuzzy matching fallback."
                )
                self._available = False

    @property
    def is_available(self) -> bool:
        """Check if Ollama is available."""
        self._ensure_client()
        return self._available

    def get_embedding(self, text: str) -> np.ndarray | None:
        """Get embedding for a single text string."""
        if not self.is_available:
            return None

        try:
            response = self._client.embed(model=EMBEDDING_MODEL, input=text)
            # ollama.embed returns {"embeddings": [[...]]}
            return np.array(response["embeddings"][0], dtype=np.float32)
        except Exception as e:
            logger.warning(f"Embedding failed for '{text[:50]}': {e}")
            return None

    def get_embeddings_batch(self, texts: list[str]) -> list[np.ndarray | None]:
        """Get embeddings for a batch of texts."""
        if not self.is_available:
            return [None] * len(texts)

        results = []
        # Process in batches of 32 to avoid overloading
        for i in range(0, len(texts), 32):
            batch = texts[i : i + 32]
            try:
                response = self._client.embed(model=EMBEDDING_MODEL, input=batch)
                for emb in response["embeddings"]:
                    results.append(np.array(emb, dtype=np.float32))
            except Exception as e:
                logger.warning(f"Batch embedding failed: {e}")
                results.extend([None] * len(batch))

        return results

    def cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        """Compute cosine similarity between two vectors."""
        if a is None or b is None:
            return 0.0
        dot = np.dot(a, b)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(dot / (norm_a * norm_b))

    def find_most_similar(
        self, query: str, candidates: list[str], threshold: float = 0.7
    ) -> tuple[str | None, float]:
        """
        Find the most similar candidate to the query.
        Returns (best_match, similarity_score) or (None, 0.0) if below threshold.
        """
        query_emb = self.get_embedding(query)
        if query_emb is None:
            return None, 0.0

        candidate_embs = self.get_embeddings_batch(candidates)

        best_match = None
        best_score = 0.0

        for candidate, emb in zip(candidates, candidate_embs):
            if emb is not None:
                score = self.cosine_similarity(query_emb, emb)
                if score > best_score:
                    best_score = score
                    best_match = candidate

        if best_score >= threshold:
            return best_match, best_score
        return None, best_score
