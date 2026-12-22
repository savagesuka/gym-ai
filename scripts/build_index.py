#!/usr/bin/env python3
"""Сборка FAISS-индекса для RAG (R-1/R-3).

Пример:
  python scripts/build_index.py --exercises data/exercises.json --kb data/kb \
      --out artifacts/index [--force]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gym_ai.retrieval.config import DEFAULT_EMBEDDING_MODEL
from gym_ai.retrieval.embedder import Embedder
from gym_ai.retrieval.indexer import build_index


def main() -> int:
    parser = argparse.ArgumentParser(description="Build FAISS retrieval index")
    parser.add_argument("--exercises", default="data/exercises.json")
    parser.add_argument("--kb", default="data/kb")
    parser.add_argument("--out", default="artifacts/index")
    parser.add_argument("--force", action="store_true", help="Rebuild even if index is fresh")
    parser.add_argument("--max-tokens", type=int, default=600)
    parser.add_argument("--overlap", type=float, default=0.15)
    parser.add_argument("--embedding-model", default=None)
    args = parser.parse_args()

    embedder = Embedder(model_name=args.embedding_model or DEFAULT_EMBEDDING_MODEL)
    started = time.perf_counter()
    manifest = build_index(
        exercises_path=args.exercises,
        kb_dir=args.kb,
        out_dir=args.out,
        embedder=embedder,
        force=args.force,
        max_chunk_tokens=args.max_tokens,
        chunk_overlap=args.overlap,
    )
    elapsed = time.perf_counter() - started
    print(
        f"[build_index] done in {elapsed:.1f}s | model={manifest['embedding_model']} "
        f"dim={manifest['dim']} vectors={manifest['n_vectors']}"
    )
    print(f"[build_index] manifest: {Path(args.out) / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
