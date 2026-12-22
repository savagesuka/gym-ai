import math

import pytest

from gym_ai.retrieval import metrics


def _rel(*items):
    return [{"kind": k, "id": i, "grade": g} for k, i, g in items]


def test_recall_at_k_basic():
    rel = _rel(("exercise", "a", 2), ("exercise", "b", 1))
    retrieved = [("exercise", "x"), ("exercise", "a")]
    assert metrics.recall_at_k(retrieved, rel, 5) == pytest.approx(0.5)
    assert metrics.recall_at_k(retrieved, rel, 1) == 0.0


def test_mrr_first_relevant_rank():
    rel = _rel(("exercise", "a", 2))
    retrieved = [("exercise", "x"), ("exercise", "y"), ("exercise", "a")]
    assert metrics.reciprocal_rank_at_k(retrieved, rel, 10) == pytest.approx(1 / 3)
    assert metrics.reciprocal_rank_at_k(retrieved, rel, 2) == 0.0


def test_mrr_relevant_at_rank_one():
    rel = _rel(("exercise", "a", 1), ("exercise", "b", 1))
    retrieved = [("exercise", "a"), ("exercise", "b")]
    assert metrics.reciprocal_rank_at_k(retrieved, rel, 10) == 1.0


def test_ndcg_manual_rank1_grade2():
    rel = _rel(("exercise", "a", 2))
    retrieved = [("exercise", "a")]
    assert metrics.ndcg_at_k(retrieved, rel, 10) == pytest.approx(1.0)


def test_ndcg_manual_rank3_grade2():
    rel = _rel(("exercise", "a", 2))
    retrieved = [("exercise", "x"), ("exercise", "y"), ("exercise", "a")]
    assert metrics.ndcg_at_k(retrieved, rel, 10) == pytest.approx(0.5)


def test_ndcg_manual_grade1_rank2():
    rel = _rel(("exercise", "a", 1))
    retrieved = [("exercise", "x"), ("exercise", "a")]
    expected = 1 / math.log2(3)
    assert metrics.ndcg_at_k(retrieved, rel, 10) == pytest.approx(expected)


def test_ndcg_graded_manual():
    rel = _rel(("exercise", "a", 2), ("exercise", "b", 1))
    retrieved = [("exercise", "x"), ("exercise", "b"), ("exercise", "a")]
    dcg = 1 / math.log2(3) + 3 / math.log2(4)
    idcg = 3 / math.log2(2) + 1 / math.log2(3)
    assert metrics.ndcg_at_k(retrieved, rel, 10) == pytest.approx(dcg / idcg)


def test_ndcg_respects_k():
    rel = _rel(("exercise", "a", 2))
    retrieved = [("exercise", "x"), ("exercise", "y"), ("exercise", "a")]
    assert metrics.ndcg_at_k(retrieved, rel, 2) == 0.0


def test_kind_separation():
    rel = _rel(("exercise", "a", 2), ("knowledge", "doc", 1))
    retrieved = [("knowledge", "doc"), ("exercise", "a")]
    assert metrics.recall_at_k(retrieved, rel, 1) == pytest.approx(0.5)
    assert metrics.recall_at_k(retrieved, rel, 2) == pytest.approx(1.0)


def test_latency_stats():
    values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    stats = metrics.latency_stats(values)
    assert stats["p50_ms"] == pytest.approx(5.5)
    assert stats["p95_ms"] == pytest.approx(9.55)
    assert metrics.percentile([], 50) == 0.0
