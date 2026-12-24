import json

import pytest

from gym_ai.retrieval.indexer import build_index
from gym_ai.retrieval.models import SearchFilters


def test_index_manifest_and_meta(seed_index_dir):
    manifest = json.loads((seed_index_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["n_exercises"] == 20
    assert manifest["n_vectors"] == manifest["n_exercises"] + manifest["n_chunks"]
    lines = (seed_index_dir / "meta.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == manifest["n_vectors"]
    assert manifest["embedding_model"] == "fake-hash-256"
    assert manifest["dim"] == 256


def test_build_index_idempotent(tmp_path):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from conftest import FakeEmbedder

    root = Path(__file__).resolve().parents[1]
    out = tmp_path / "индекс"
    m1 = build_index(
        root / "data/seed/exercises.json", root / "data/seed/kb", out,
        embedder=FakeEmbedder(), verbose=False,
    )
    m2 = build_index(
        root / "data/seed/exercises.json", root / "data/seed/kb", out,
        embedder=FakeEmbedder(), verbose=False,
    )
    assert m1["built_at"] == m2["built_at"]
    m3 = build_index(
        root / "data/seed/exercises.json", root / "data/seed/kb", out,
        embedder=FakeEmbedder(), force=True, verbose=False,
    )
    assert m3["source_hash"] == m1["source_hash"]


def test_dense_search_finds_bench_press(seed_retriever):
    docs = seed_retriever.search("жим лёжа", k=5, kind="exercise")
    assert docs
    assert docs[0].id == "barbell_bench_press"
    assert docs[0].kind == "exercise"
    assert docs[0].source.startswith("exercises.json#")


def test_filter_include_equipment(seed_retriever):
    docs = seed_retriever.search(
        "присед", k=10, kind="exercise", filters=SearchFilters(include_equipment=["dumbbell"])
    )
    assert docs
    for d in docs:
        assert set(d.metadata["equipment"]) <= {"dumbbell", "bench", "bodyweight"}


def test_filter_exclude_equipment(seed_retriever):
    docs = seed_retriever.search(
        "жим", k=10, kind="exercise", filters=SearchFilters(exclude_equipment=["barbell"])
    )
    assert docs
    for d in docs:
        assert "barbell" not in d.metadata["equipment"]


def test_filter_include_muscle(seed_retriever):
    docs = seed_retriever.search(
        "упражнение", k=10, kind="exercise", filters=SearchFilters(include_muscles=["chest"])
    )
    assert docs
    for d in docs:
        muscles = set(d.metadata["primary_muscles"]) | set(d.metadata["secondary_muscles"])
        assert "chest" in muscles


def test_filter_exclude_load_tags(seed_retriever):
    docs = seed_retriever.search(
        "присед", k=10, kind="exercise", filters=SearchFilters(exclude_load_tags=["knee_load"])
    )
    for d in docs:
        assert "knee_load" not in d.metadata.get("load_tags", [])


def test_filter_difficulty_max(seed_retriever):
    docs = seed_retriever.search(
        "упражнение", k=20, kind="exercise", filters=SearchFilters(difficulty_max="beginner")
    )
    assert docs
    for d in docs:
        assert d.metadata["difficulty"] == "beginner"


def test_filter_home_context(seed_retriever):
    docs = seed_retriever.search(
        "упражнение", k=20, kind="exercise", filters=SearchFilters(home_context=True)
    )
    for d in docs:
        eq = set(d.metadata["equipment"])
        assert eq <= {"bodyweight", "dumbbell", "bands", "kettlebell", "pullup_bar", "bench"}


def test_filter_knowledge_category(seed_retriever):
    docs = seed_retriever.search(
        "белок", k=10, kind="knowledge", filters=SearchFilters(category="nutrition")
    )
    assert docs
    for d in docs:
        assert d.metadata["category"] == "nutrition"
        assert d.kind == "knowledge"


def test_dedup_and_kind(seed_retriever):
    docs = seed_retriever.search("упражнение на спину", k=20, kind="all")
    keys = [(d.kind, d.id) for d in docs]
    assert len(keys) == len(set(keys))
    assert len(docs) <= 20


def test_empty_result_and_fallback(seed_retriever):
    docs = seed_retriever.search(
        "присед", k=5, kind="exercise", filters=SearchFilters(include_muscles=["nope"])
    )
    assert docs == []
    fallback = seed_retriever.search_with_fallback(
        "присед", k=5, filters=SearchFilters(include_muscles=["nope"])
    )
    assert fallback


def test_rrf_order_formula(seed_retriever):
    d1 = {"id": "a", "kind": "exercise", "title": "A", "text": "a", "metadata": {}}
    d2 = {"id": "b", "kind": "exercise", "title": "B", "text": "b", "metadata": {}}
    d3 = {"id": "c", "kind": "exercise", "title": "C", "text": "c", "metadata": {}}
    fused = seed_retriever._rrf([(d1, 0.9), (d2, 0.8)], [(d2, 5.0), (d3, 4.0)], k=3)
    # d2: 1/62 + 1/61 — лучший; d1: 1/61; d3: 1/62
    assert [doc["id"] for doc, _ in fused] == ["b", "a", "c"]
    assert fused[0][1] == pytest.approx(1 / 62 + 1 / 61)


def test_hybrid_mode_returns_docs(seed_retriever):
    docs = seed_retriever.search("жим лёжа", k=5)
    assert docs
    assert all(0 < d.score < 1 for d in docs)  # RRF scores


def test_hybrid_rerank_falls_back_without_model(seed_retriever):
    seed_retriever.config = seed_retriever.config.with_(mode="hybrid_rerank", reranker_model="nonexistent/model")
    docs = seed_retriever.search("жим лёжа", k=5)
    assert docs
