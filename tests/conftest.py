import hashlib
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from gym_ai.retrieval.config import RetrievalConfig
from gym_ai.retrieval.indexer import build_index
from gym_ai.retrieval.retrieval_service import RetrievalService
from gym_ai.retrieval.retriever import Retriever

TOKEN_RE = re.compile(r"[а-яёa-z0-9]+", re.IGNORECASE)


class FakeEmbedder:
    """Детерминированный лексический эмбеддер для быстрых юнит-тестов."""

    model_name = "fake-hash-256"

    def __init__(self, dim: int = 256):
        self.dim = dim

    def _embed(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dim, dtype=np.float32)
        low = (text or "").lower().replace("ё", "е")
        for word in TOKEN_RE.findall(low):
            grams = [word] + [word[i : i + 4] for i in range(max(0, len(word) - 3))]
            for gram in grams:
                h = int(hashlib.md5(gram.encode("utf-8")).hexdigest()[:8], 16)
                vec[h % self.dim] += 1.0 if (h >> 8) & 1 else -1.0
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec /= norm
        return vec

    def encode_documents(self, texts, batch_size=None):
        texts = [str(t) for t in texts]
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        return np.vstack([self._embed(t) for t in texts]).astype(np.float32)

    def encode_query(self, text):
        return self._embed(str(text))


@pytest.fixture(scope="session")
def seed_index_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("seed_index")
    build_index(
        exercises_path=ROOT / "data" / "seed" / "exercises.json",
        kb_dir=ROOT / "data" / "seed" / "kb",
        out_dir=out,
        embedder=FakeEmbedder(),
        force=True,
        verbose=False,
    )
    return out


@pytest.fixture
def seed_retriever(seed_index_dir):
    return Retriever(
        index_dir=seed_index_dir,
        embedder=FakeEmbedder(),
        config=RetrievalConfig(mode="hybrid"),
    )


@pytest.fixture
def seed_service(seed_retriever):
    return RetrievalService(retriever=seed_retriever, config=seed_retriever.config)
