"""Конфигурация retrieval (R-5)."""
from __future__ import annotations

import os
from dataclasses import dataclass, replace

DEFAULT_EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
DEFAULT_RERANKER_MODEL = "DiTy/cross-encoder-russian-msmarco"


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class RetrievalConfig:
    """Параметры retriever'а. Переопределяются переменными окружения."""

    mode: str = "hybrid"  # dense | hybrid | hybrid_rerank
    k: int = 5
    overfetch: int = 200
    rrf_k: int = 60
    w_dense: float = 1.0
    w_bm25: float = 1.0
    min_score: float = 0.0
    reranker_enabled: bool = False
    reranker_model: str = DEFAULT_RERANKER_MODEL
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    max_chunk_tokens: int = 600
    chunk_overlap: float = 0.15

    @classmethod
    def from_env(cls) -> RetrievalConfig:
        """Собирает конфиг из окружения (дефолты — итоговый конфиг R-8)."""
        cfg = cls()
        cfg.mode = os.getenv("RETRIEVAL_MODE", cfg.mode).strip().lower() or cfg.mode
        cfg.k = _env_int("RETRIEVAL_K", cfg.k)
        cfg.overfetch = _env_int("RETRIEVAL_OVERFETCH", cfg.overfetch)
        cfg.rrf_k = _env_int("RRF_K", cfg.rrf_k)
        cfg.w_dense = _env_float("W_DENSE", cfg.w_dense)
        cfg.w_bm25 = _env_float("W_BM25", cfg.w_bm25)
        cfg.min_score = _env_float("RETRIEVAL_MIN_SCORE", cfg.min_score)
        cfg.reranker_enabled = _env_bool("RERANKER_ENABLED", cfg.reranker_enabled)
        cfg.reranker_model = os.getenv("RERANKER_MODEL", cfg.reranker_model)
        cfg.embedding_model = os.getenv("EMBEDDING_MODEL", cfg.embedding_model)
        cfg.max_chunk_tokens = _env_int("CHUNK_MAX_TOKENS", cfg.max_chunk_tokens)
        cfg.chunk_overlap = _env_float("CHUNK_OVERLAP", cfg.chunk_overlap)
        if cfg.reranker_enabled:
            cfg.mode = "hybrid_rerank"
        return cfg

    def validated(self) -> RetrievalConfig:
        if self.mode not in {"dense", "hybrid", "hybrid_rerank"}:
            raise ValueError(f"Unknown retrieval mode: {self.mode}")
        return self

    def with_(self, **kwargs) -> RetrievalConfig:
        return replace(self, **kwargs)
