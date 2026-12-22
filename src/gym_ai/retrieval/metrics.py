"""Метрики retrieval (R-2/D-6): Recall@k, MRR@10, nDCG@10, латентность."""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from statistics import mean
from typing import Any

GRADES = (1, 2)


def _key(item: Any) -> tuple[str, str]:
    if isinstance(item, tuple) and len(item) >= 2:
        return (str(item[0]), str(item[1]))
    if isinstance(item, dict):
        return (str(item["kind"]), str(item["id"]))
    return (str(item.kind), str(item.id))


def relevant_map(relevant: Iterable[Any]) -> dict[tuple[str, str], int]:
    """Приводит список relevant[{kind,id,grade}] к dict[(kind,id)] = grade."""
    result: dict[tuple[str, str], int] = {}
    if isinstance(relevant, dict):
        for key, grade in relevant.items():
            result[_key(key)] = int(grade)
        return result
    for item in relevant:
        if isinstance(item, dict):
            result[(str(item["kind"]), str(item["id"]))] = int(item.get("grade", 1))
        else:
            key = _key(item)
            grade = getattr(item, "grade", 1)
            result[key] = int(grade)
    return result


def recall_at_k(retrieved: Sequence[Any], relevant: Iterable[Any], k: int) -> float:
    """Доля релевантных (grade >= 1), попавших в топ-k."""
    rel = relevant_map(relevant)
    if not rel:
        return 0.0
    top = {_key(item) for item in list(retrieved)[:k]}
    hits = sum(1 for key in top if key in rel and rel[key] >= 1)
    return hits / len(rel)


def reciprocal_rank_at_k(retrieved: Sequence[Any], relevant: Iterable[Any], k: int = 10) -> float:
    """1/rank первого релевантного в топ-k; 0, если релевантных нет."""
    rel = relevant_map(relevant)
    for rank, item in enumerate(list(retrieved)[:k], start=1):
        if rel.get(_key(item), 0) >= 1:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved: Sequence[Any], relevant: Iterable[Any], k: int = 10) -> float:
    """nDCG@k с graded relevance: DCG = Σ (2^grade - 1) / log2(rank + 1)."""
    rel = relevant_map(relevant)
    if not rel:
        return 0.0
    dcg = 0.0
    for rank, item in enumerate(list(retrieved)[:k], start=1):
        grade = rel.get(_key(item), 0)
        if grade > 0:
            dcg += (2**grade - 1) / math.log2(rank + 1)
    grades = sorted((g for g in rel.values() if g > 0), reverse=True)[:k]
    idcg = sum((2**g - 1) / math.log2(rank + 1) for rank, g in enumerate(grades, start=1))
    if idcg == 0:
        return 0.0
    return dcg / idcg


def percentile(values: Sequence[float], p: float) -> float:
    """Перцентиль p (0..100) по методу линейной интерполяции."""
    if not values:
        return 0.0
    data = sorted(values)
    if len(data) == 1:
        return float(data[0])
    rank = (len(data) - 1) * (p / 100.0)
    lower = int(math.floor(rank))
    upper = int(math.ceil(rank))
    weight = rank - lower
    return float(data[lower] * (1 - weight) + data[upper] * weight)


def latency_stats(latencies_ms: Sequence[float]) -> dict[str, float]:
    return {
        "p50_ms": percentile(latencies_ms, 50),
        "p95_ms": percentile(latencies_ms, 95),
        "mean_ms": float(mean(latencies_ms)) if latencies_ms else 0.0,
    }


def aggregate(per_query: dict[str, dict[str, float]]) -> dict[str, float]:
    """Средние по запросам: recall@5, recall@10, mrr@10, ndcg@10."""
    keys = ["recall@5", "recall@10", "mrr@10", "ndcg@10"]
    if not per_query:
        return {k: 0.0 for k in keys}
    return {k: float(mean(v[k] for v in per_query.values())) for k in keys}
