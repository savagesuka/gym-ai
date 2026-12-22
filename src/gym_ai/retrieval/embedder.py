"""Эмбеддер для RAG (R-1).

Ленивая загрузка sentence-transformers, кэш эмбеддингов по хэшу текста,
префиксы query/passage для e5, L2-нормализация.
"""
from __future__ import annotations

import hashlib
import os
from collections.abc import Iterable, Sequence
from pathlib import Path

import numpy as np

from .config import DEFAULT_EMBEDDING_MODEL

DEFAULT_CACHE_DIR = Path("artifacts/cache/embeddings")


class Embedder:
    """Обёртка над SentenceTransformer с кэшем и префиксами e5."""

    def __init__(
        self,
        model_name: str | None = None,
        device: str = "cpu",
        batch_size: int = 32,
        normalize: bool = True,
        cache_dir: str | os.PathLike | None = None,
        use_cache: bool = True,
    ) -> None:
        self.model_name = model_name or os.getenv("EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL
        self.device = device
        self.batch_size = batch_size
        self.normalize = normalize
        self.cache_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
        self.use_cache = use_cache
        self._model = None
        self._is_e5 = "e5" in self.model_name.lower()

    # --- model lifecycle -------------------------------------------------
    @property
    def model(self):
        if self._model is None:
            os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
            from sentence_transformers import SentenceTransformer

            local_only = os.getenv("HF_HUB_OFFLINE", "0").lower() in {"1", "true", "yes"}
            self._model = SentenceTransformer(
                self.model_name,
                device=self.device,
                local_files_only=local_only,
            )
        return self._model

    @property
    def dim(self) -> int:
        return int(self.model.get_sentence_embedding_dimension())

    # --- prefixes / cache ------------------------------------------------
    def _prefix(self, text: str, kind: str) -> str:
        if not self._is_e5:
            return text
        return f"{kind}: {text}"

    def _cache_key(self, text: str, kind: str) -> str:
        raw = f"{self.model_name}\x00{kind}\x00{text}".encode()
        return hashlib.sha256(raw).hexdigest()

    def _cache_path(self, key: str) -> Path:
        return self.cache_dir / key[:2] / f"{key}.npy"

    def _load_cached(self, key: str) -> np.ndarray | None:
        if not self.use_cache:
            return None
        path = self._cache_path(key)
        if path.exists():
            try:
                vec = np.load(path)
                if vec.ndim == 1:
                    return vec.astype(np.float32)
            except Exception:
                return None
        return None

    def _save_cached(self, key: str, vec: np.ndarray) -> None:
        if not self.use_cache:
            return
        path = self._cache_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp.npy")
        np.save(tmp, vec.astype(np.float32))
        os.replace(tmp, path)

    # --- public API ------------------------------------------------------
    def _encode_texts(self, texts: Sequence[str], kind: str, batch_size: int | None = None) -> np.ndarray:
        prepared = [self._prefix(t, kind) for t in texts]
        bs = batch_size or self.batch_size
        vectors = self.model.encode(
            prepared,
            batch_size=bs,
            normalize_embeddings=self.normalize,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        arr = np.asarray(vectors, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        if self.normalize:
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            arr = arr / norms
        return arr.astype(np.float32)

    def encode_documents(self, texts: Iterable[str], batch_size: int | None = None) -> np.ndarray:
        """Кодирует документы (passage) батчами, используя кэш по хэшу текста."""
        texts = [str(t) for t in texts]
        n = len(texts)
        if n == 0:
            return np.zeros((0, 0), dtype=np.float32)

        result: list[np.ndarray | None] = [None] * n
        pending_idx: list[int] = []
        pending_texts: list[str] = []
        pending_keys: list[str] = []

        for i, text in enumerate(texts):
            key = self._cache_key(text, "passage")
            cached = self._load_cached(key)
            if cached is not None:
                result[i] = cached
            else:
                pending_idx.append(i)
                pending_texts.append(text)
                pending_keys.append(key)

        if pending_texts:
            unique_keys: dict[str, str] = {}
            unique_texts: list[str] = []
            for key, text in zip(pending_keys, pending_texts):
                if key not in unique_keys:
                    unique_keys[key] = text
                    unique_texts.append(text)
            vectors = self._encode_texts(unique_texts, "passage", batch_size=batch_size)
            by_key = {key: vectors[j] for j, key in enumerate(unique_keys)}
            for idx, key in zip(pending_idx, pending_keys):
                vec = by_key[key]
                result[idx] = vec
                self._save_cached(key, vec)

        return np.vstack([r for r in result if r is not None]).astype(np.float32)

    def encode_query(self, text: str) -> np.ndarray:
        """Кодирует один запрос (query) и возвращает L2-нормализованный вектор."""
        return self._encode_texts([str(text)], "query", batch_size=1)[0]
