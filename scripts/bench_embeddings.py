#!/usr/bin/env python3
"""Бенчмарк эмбеддингов на seed-данных (R-0).

Измеряет Recall@3 на 12 запросах, время кодирования 100 текстов на CPU,
размер модели на диске и размерность вектора.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gym_ai.retrieval import metrics
from gym_ai.retrieval.chunker import chunk_exercises, chunk_kb_dir
from gym_ai.retrieval.embedder import Embedder

DEFAULT_MODELS = [
    "intfloat/multilingual-e5-small",
    "intfloat/multilingual-e5-base",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
]

EXTRA_QUERIES = [
    {
        "id": "bx01",
        "query": "жим гантелей лёжа",
        "category": "seed",
        "relevant": [{"kind": "exercise", "id": "dumbbell_bench_press", "grade": 2}],
    },
    {
        "id": "bx02",
        "query": "программа тренировок на массу для опытного",
        "category": "seed",
        "relevant": [
            {"kind": "knowledge", "id": "seed_full_body_split", "grade": 1},
            {"kind": "knowledge", "id": "seed_progression", "grade": 2},
        ],
    },
]


def _model_disk_size(model_name: str) -> int:
    try:
        from huggingface_hub import scan_cache_dir

        info = scan_cache_dir()
        for repo in info.repos:
            if repo.repo_id == model_name:
                return int(repo.size_on_disk)
    except Exception:
        pass
    # fallback: посчитать snapshot-файлы
    cache = Path.home() / ".cache" / "huggingface" / "hub" / ("models--" + model_name.replace("/", "--"))
    if cache.exists():
        total = 0
        for p in cache.rglob("*"):
            if p.is_file() and p.name != "refs" and ".no_exist" not in str(p):
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
        return total
    return 0


def bench_model(model_name: str, docs: list[dict[str, Any]], queries: list[dict[str, Any]]) -> dict[str, Any]:
    from rank_bm25 import BM25Okapi  # noqa: F401  (проверка окружения)

    embedder = Embedder(model_name=model_name, cache_dir="artifacts/cache/embeddings")
    started = time.perf_counter()
    doc_vectors = embedder.encode_documents([d["text"] for d in docs])
    index_time = time.perf_counter() - started

    # 100 текстов (циклически) — время кодирования на CPU
    texts100 = [docs[i % len(docs)]["text"] for i in range(100)]
    # отдельный embedder без кэша для чистого замера
    raw_embedder = Embedder(model_name=model_name, use_cache=False)
    # прогреваем модель
    _ = raw_embedder.encode_documents([texts100[0]])
    t0 = time.perf_counter()
    _ = raw_embedder.encode_documents(texts100, batch_size=32)
    encode_time = time.perf_counter() - t0

    retrieved_list = []
    for q in queries:
        qvec = embedder.encode_query(q["query"])
        scores = doc_vectors @ qvec
        order = np.argsort(scores)[::-1][:3]
        retrieved = [{"kind": docs[int(i)]["kind"], "id": docs[int(i)]["id"]} for i in order]
        retrieved_list.append((q, retrieved))

    recalls = [metrics.recall_at_k(ret, q["relevant"], 3) for q, ret in retrieved_list]
    recall3 = float(sum(recalls) / len(recalls)) if recalls else 0.0

    result = {
        "model": model_name,
        "dim": int(doc_vectors.shape[1]),
        "n_docs": len(docs),
        "n_queries": len(queries),
        "recall@3": round(recall3, 4),
        "encode_100_texts_sec": round(encode_time, 3),
        "index_build_sec": round(index_time, 3),
        "model_size_mb": round(_model_disk_size(model_name) / (1024 * 1024), 1),
    }
    print(json.dumps(result, ensure_ascii=False))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark embedding models on seed data")
    parser.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    parser.add_argument("--out", default="reports/embeddings_bench.json")
    parser.add_argument("--extra-bge-m3", action="store_true")
    args = parser.parse_args()

    models = list(args.models)
    if args.extra_bge_m3 and "BAAI/bge-m3" not in models:
        models.append("BAAI/bge-m3")

    docs = chunk_exercises("data/seed/exercises.json") + chunk_kb_dir("data/seed/kb")
    with (Path("data/seed/toy_queries.json")).open(encoding="utf-8") as fh:
        toy = json.load(fh)["queries"]
    queries = toy[:10] + EXTRA_QUERIES

    results = []
    for model_name in models:
        try:
            results.append(bench_model(model_name, docs, queries))
        except Exception as exc:  # noqa: BLE001
            print(f"[bench] {model_name} failed: {exc}")
            results.append({"model": model_name, "error": str(exc)})

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"docs": len(docs), "queries": len(queries), "results": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[bench] saved: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
