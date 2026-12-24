"""Сборка FAISS-индекса и манифеста (R-1/R-3)."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .chunker import chunk_exercises, chunk_kb_dir
from .embedder import Embedder


def _hash_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def compute_source_hash(
    exercises_path: Path,
    kb_dir: Path,
    embedding_model: str,
    max_chunk_tokens: int,
    chunk_overlap: float,
) -> str:
    h = hashlib.sha256()
    h.update(exercises_path.read_bytes())
    for path in sorted(kb_dir.rglob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        h.update(path.relative_to(kb_dir).as_posix().encode())
        h.update(_hash_file(path).encode())
    h.update(f"{embedding_model}|{max_chunk_tokens}|{chunk_overlap}".encode())
    return h.hexdigest()


def build_index(
    exercises_path: str | Path,
    kb_dir: str | Path,
    out_dir: str | Path,
    embedder: Embedder | None = None,
    force: bool = False,
    max_chunk_tokens: int = 600,
    chunk_overlap: float = 0.15,
    verbose: bool = True,
) -> dict[str, Any]:
    """Строит/обновляет индекс. Идемпотентно по manifest.source_hash + --force."""
    exercises_path = Path(exercises_path)
    kb_dir = Path(kb_dir)
    out_dir = Path(out_dir)
    embedder = embedder or Embedder()

    manifest_path = out_dir / "manifest.json"
    index_path = out_dir / "index.faiss"
    meta_path = out_dir / "meta.jsonl"

    source_hash = compute_source_hash(
        exercises_path, kb_dir, embedder.model_name, max_chunk_tokens, chunk_overlap
    )

    if not force and manifest_path.exists() and index_path.exists() and meta_path.exists():
        try:
            old = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            old = {}
        if old.get("source_hash") == source_hash:
            if verbose:
                print(
                    f"[build_index] up-to-date: {out_dir} "
                    f"(n_vectors={old.get('n_vectors')}, model={old.get('embedding_model')})"
                )
            return old

    exercise_docs = chunk_exercises(exercises_path)
    kb_docs = chunk_kb_dir(kb_dir, max_tokens=max_chunk_tokens, overlap=chunk_overlap)
    docs = exercise_docs + kb_docs
    texts = [d["text"] for d in docs]

    vectors = embedder.encode_documents(texts)
    if vectors.size == 0:
        raise RuntimeError("No documents to index")

    import faiss

    faiss_index = faiss.IndexFlatIP(vectors.shape[1])
    faiss_index.add(vectors)

    out_dir.mkdir(parents=True, exist_ok=True)
    # Python handles Unicode paths on Windows where FAISS uses narrow filenames.
    with index_path.open("wb") as stream:
        faiss.write_index(faiss_index, faiss.PyCallbackIOWriter(stream.write))

    with meta_path.open("w", encoding="utf-8") as fh:
        for doc in docs:
            fh.write(json.dumps(doc, ensure_ascii=False) + "\n")

    manifest = {
        "embedding_model": embedder.model_name,
        "dim": int(vectors.shape[1]),
        "n_exercises": len(exercise_docs),
        "n_docs": len({c["metadata"]["doc_id"] for c in kb_docs}),
        "n_chunks": len(kb_docs),
        "n_vectors": len(docs),
        "built_at": datetime.now(UTC).isoformat(),
        "source_hash": source_hash,
        "chunker": {"max_chunk_tokens": max_chunk_tokens, "overlap": chunk_overlap},
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if verbose:
        print(
            f"[build_index] built: {out_dir} | exercises={manifest['n_exercises']} "
            f"kb_docs={manifest['n_docs']} kb_chunks={manifest['n_chunks']} "
            f"vectors={manifest['n_vectors']} dim={manifest['dim']}"
        )
    return manifest


def index_is_fresh(index_dir: str | Path) -> bool:
    root = Path(index_dir)
    return (root / "index.faiss").exists() and (root / "meta.jsonl").exists() and (
        root / "manifest.json"
    ).exists()
