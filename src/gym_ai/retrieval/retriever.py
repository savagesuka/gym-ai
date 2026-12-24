"""Dense + гибридный retriever с фильтрами (R-4/R-5)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .config import RetrievalConfig
from .embedder import Embedder
from .indexer import index_is_fresh
from .models import RetrievedDoc, SearchFilters, ensure_filters
from .tokenize import tokenize

DIFFICULTY_ORDER = {"beginner": 0, "intermediate": 1, "advanced": 2}
# home_basic из taxonomy: домашний инвентарь. В упражнениях тега home_basic нет,
# поэтому разворачиваем его в реальные доступные дома снаряды.
HOME_EQUIPMENT = {"bodyweight", "dumbbell", "bands", "kettlebell", "pullup_bar", "bench"}


def _expand_equipment(items: list[str]) -> set[str]:
    result: set[str] = set()
    for item in items:
        if item == "home_basic":
            result |= HOME_EQUIPMENT
        else:
            result.add(item)
    return result


class Retriever:
    """Загружает индекс один раз и ищет по нему (dense/hybrid/hybrid_rerank)."""

    def __init__(
        self,
        index_dir: str | Path = "artifacts/index",
        embedder: Embedder | None = None,
        config: RetrievalConfig | None = None,
    ) -> None:
        self.index_dir = Path(index_dir)
        if not index_is_fresh(self.index_dir):
            raise FileNotFoundError(
                f"Index not built: {self.index_dir}. "
                "Run: python scripts/build_index.py --exercises data/exercises.json "
                "--kb data/kb --out artifacts/index"
            )
        self.config = (config or RetrievalConfig.from_env()).validated()
        self.manifest = json.loads((self.index_dir / "manifest.json").read_text(encoding="utf-8"))
        self.docs: list[dict[str, Any]] = []
        with (self.index_dir / "meta.jsonl").open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    self.docs.append(json.loads(line))
        if embedder is None:
            model_name = self.manifest.get("embedding_model") or self.config.embedding_model
            embedder = Embedder(model_name=model_name)
        self.embedder = embedder

        import faiss

        with (self.index_dir / "index.faiss").open("rb") as stream:
            self.faiss_index = faiss.read_index(faiss.PyCallbackIOReader(stream.read))
        self._bm25 = None
        self._bm25_docs: list[dict[str, Any]] = self.docs
        self._reranker = None

    # --- BM25 / reranker (lazy) -----------------------------------------
    @property
    def bm25(self):
        if self._bm25 is None:
            from rank_bm25 import BM25Okapi

            corpus = [list(tokenize(d["text"])) for d in self.docs]
            self._bm25 = BM25Okapi(corpus)
        return self._bm25

    def _get_reranker(self):
        if self._reranker is None:
            from sentence_transformers import CrossEncoder

            self._reranker = CrossEncoder(self.config.reranker_model, device="cpu")
        return self._reranker

    # --- filters ---------------------------------------------------------
    @staticmethod
    def _passes_filters(doc: dict[str, Any], filters: SearchFilters) -> bool:
        kind = doc.get("kind")
        meta = doc.get("metadata") or {}
        if kind == "exercise":
            equipment = set(meta.get("equipment") or [])
            if filters.exclude_ids and doc.get("id") in set(filters.exclude_ids):
                return False
            include_equipment = _expand_equipment(list(filters.include_equipment or []))
            if include_equipment:
                allowed_eq = include_equipment | {"bodyweight"}
                # скамья — вспомогательное оборудование: не запрещаем её при
                # запросе "с гантелями/на тренажёрах", но не добавляем к "свой вес"
                if include_equipment - {"bodyweight"}:
                    allowed_eq = allowed_eq | {"bench"}
                if not equipment <= allowed_eq:
                    return False
            elif filters.home_context:
                if not equipment <= HOME_EQUIPMENT:
                    return False
            if filters.exclude_equipment and equipment & set(filters.exclude_equipment):
                return False
            if filters.exclude_load_tags and set(meta.get("load_tags") or []) & set(
                filters.exclude_load_tags
            ):
                return False
            muscles = set(meta.get("primary_muscles") or []) | set(
                meta.get("secondary_muscles") or []
            )
            if filters.include_muscles and not (muscles & set(filters.include_muscles)):
                return False
            if filters.exclude_muscles and set(meta.get("primary_muscles") or []) & set(
                filters.exclude_muscles
            ):
                return False
            if filters.difficulty_max:
                d = meta.get("difficulty")
                max_rank = DIFFICULTY_ORDER.get(filters.difficulty_max)
                if max_rank is not None and DIFFICULTY_ORDER.get(d, 99) > max_rank:
                    return False
            return True
        if kind == "knowledge":
            if filters.exclude_ids and doc.get("id") in set(filters.exclude_ids):
                return False
            if filters.category:
                categories = [c.strip() for c in str(filters.category).split(",") if c.strip()]
                if categories and meta.get("category") not in categories:
                    return False
            if filters.goals and not (set(meta.get("goals") or []) & set(filters.goals)):
                return False
            if filters.levels and not (set(meta.get("levels") or []) & set(filters.levels)):
                return False
            return True
        return True

    def _matches_kind(self, doc: dict[str, Any], kind: str) -> bool:
        return kind == "all" or doc.get("kind") == kind

    @staticmethod
    def _to_doc(doc: dict[str, Any], score: float) -> RetrievedDoc:
        return RetrievedDoc(
            id=doc["id"],
            kind=doc["kind"],
            title=doc["title"],
            text=doc["text"],
            score=float(score),
            metadata=doc.get("metadata") or {},
            source=doc.get("source", ""),
        )

    @staticmethod
    def _dedupe(scored: list[tuple[dict[str, Any], float]]) -> list[tuple[dict[str, Any], float]]:
        seen: set[tuple[str, str]] = set()
        result: list[tuple[dict[str, Any], float]] = []
        for doc, score in scored:
            key = (doc["kind"], doc["id"])
            if key in seen:
                continue
            seen.add(key)
            result.append((doc, score))
        return result

    def _fetch_n(self, k: int) -> int:
        return max(k, min(k * 10, int(self.config.overfetch)))

    # --- dense / bm25 ----------------------------------------------------
    def _dense(self, query: str, k: int, filters: SearchFilters, kind: str) -> list[tuple[dict[str, Any], float]]:
        qvec = self.embedder.encode_query(query)
        fetch_n = min(self._fetch_n(k), max(1, len(self.docs)))
        scores, idxs = self.faiss_index.search(np.asarray([qvec], dtype=np.float32), fetch_n)
        scored: list[tuple[dict[str, Any], float]] = []
        for score, idx in zip(scores[0], idxs[0]):
            if idx < 0:
                continue
            score = float(score)
            if score < self.config.min_score:
                continue
            doc = self.docs[int(idx)]
            if not self._matches_kind(doc, kind):
                continue
            if not self._passes_filters(doc, filters):
                continue
            scored.append((doc, score))
        return self._dedupe(scored)[:k]

    def _bm25_search(self, query: str, k: int, filters: SearchFilters, kind: str) -> list[tuple[dict[str, Any], float]]:
        tokens = list(tokenize(query))
        if not tokens:
            return []
        bm25 = self.bm25
        scores = bm25.get_scores(tokens)
        order = np.argsort(scores)[::-1]
        scored: list[tuple[dict[str, Any], float]] = []
        for idx in order:
            score = float(scores[int(idx)])
            if score <= 0:
                break
            doc = self.docs[int(idx)]
            if not self._matches_kind(doc, kind):
                continue
            if not self._passes_filters(doc, filters):
                continue
            scored.append((doc, score))
            if len(scored) >= self._fetch_n(k):
                break
        return self._dedupe(scored)[: self._fetch_n(k)]

    def _rrf(
        self,
        dense: list[tuple[dict[str, Any], float]],
        bm25: list[tuple[dict[str, Any], float]],
        k: int,
    ) -> list[tuple[dict[str, Any], float]]:
        rrf_k = int(self.config.rrf_k)
        fused: dict[tuple[str, str], float] = {}
        docs: dict[tuple[str, str], dict[str, Any]] = {}
        for rank, (doc, _score) in enumerate(dense, start=1):
            key = (doc["kind"], doc["id"])
            docs[key] = doc
            fused[key] = fused.get(key, 0.0) + self.config.w_dense / (rrf_k + rank)
        for rank, (doc, _score) in enumerate(bm25, start=1):
            key = (doc["kind"], doc["id"])
            docs[key] = doc
            fused[key] = fused.get(key, 0.0) + self.config.w_bm25 / (rrf_k + rank)
        order = sorted(fused.items(), key=lambda item: item[1], reverse=True)
        return [(docs[key], score) for key, score in order[:k]]

    def _rerank(
        self, query: str, candidates: list[tuple[dict[str, Any], float]], k: int
    ) -> list[tuple[dict[str, Any], float]]:
        top = candidates[:20]
        pairs = [(query, f"{doc['title']}\n{doc['text']}") for doc, _ in top]
        scores = self._get_reranker().predict(pairs)
        reranked = sorted(
            zip([doc for doc, _ in top], [float(s) for s in scores]),
            key=lambda item: item[1],
            reverse=True,
        )
        return reranked[:k]

    # --- public ----------------------------------------------------------
    def search(
        self,
        query: str,
        k: int = 5,
        filters: SearchFilters | dict[str, Any] | None = None,
        kind: str = "all",
    ) -> list[RetrievedDoc]:
        """Поиск. kind: exercise | knowledge | all."""
        filters = ensure_filters(filters)
        mode = self.config.mode
        fetch_n = self._fetch_n(k)

        if mode == "dense":
            results = self._dense(query, k, filters, kind)
        else:
            dense = self._dense(query, fetch_n, filters, kind)
            bm25 = self._bm25_search(query, fetch_n, filters, kind)
            results = self._rrf(dense, bm25, k)
            if mode == "hybrid_rerank":
                try:
                    results = self._rerank(query, results if len(results) >= k else dense or bm25, k)
                except Exception as exc:  # noqa: BLE001 - fallback на hybrid
                    print(f"[retriever] reranker unavailable, fallback to hybrid: {exc}")
        results = self._boost_primary(results, filters)
        return [self._to_doc(doc, score) for doc, score in results[:k]]

    def _boost_primary(
        self, results: list[tuple[dict[str, Any], float]], filters: SearchFilters
    ) -> list[tuple[dict[str, Any], float]]:
        """Мягкий приоритет упражнениям, где целевая мышца — основная."""
        wanted = set(filters.include_muscles)
        prefer = set(filters.prefer_ids)
        family = set(filters.family_ids)
        boost = 0.002 if self.config.mode != "dense" else 0.02
        adjusted: list[tuple[dict[str, Any], float]] = []
        for doc, score in results:
            if doc.get("kind") == "exercise":
                if doc.get("id") in prefer:
                    score = score + boost * 8
                elif doc.get("id") in family:
                    score = score + boost * 1.5
                primary = set(doc.get("metadata", {}).get("primary_muscles") or [])
                matches = len(primary & wanted)
                if matches:
                    score = score + boost * matches
                # Каноничность: у популярных базовых упражнений больше алиасов
                # и они чаще уровня beginner (R-8, мягкий приоритет).
                md = doc.get("metadata", {})
                score += boost * (
                    0.5 * len(md.get("aliases") or [])
                    + (1.0 if md.get("difficulty") == "beginner" else 0.0)
                )
            adjusted.append((doc, score))
        adjusted.sort(key=lambda item: item[1], reverse=True)
        return adjusted

    def search_with_fallback(
        self,
        query: str,
        k: int = 5,
        filters: SearchFilters | dict[str, Any] | None = None,
        kind: str = "all",
    ) -> list[RetrievedDoc]:
        """R-6 fallback: include-фильтры → без include (exclude остаются) → пустой."""
        filters = ensure_filters(filters)
        results = self.search(query, k=k, filters=filters, kind=kind)
        if results:
            return results
        relaxed = filters.model_copy(
            update={
                "include_muscles": [],
                "include_equipment": [],
                "goals": [],
                "levels": [],
                "difficulty_max": None,
                "category": None,
                "home_context": False,
            }
        )
        results = self.search(query, k=k, filters=relaxed, kind=kind)
        if results:
            return results
        return []

    def get_exercise_doc(self, exercise_id: str) -> dict[str, Any] | None:
        for doc in self.docs:
            if doc.get("kind") == "exercise" and doc.get("id") == exercise_id:
                return doc
        return None
