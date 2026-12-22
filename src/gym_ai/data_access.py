"""Доступ к данным репозитория (data/) без тяжёлых зависимостей."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=4)
def _load_catalog_cached(path_str: str) -> tuple[dict[str, Any], ...]:
    path = Path(path_str)
    if not path.exists():
        return ()
    data = _read_json(path)
    if isinstance(data, dict):
        data = data.get("exercises", [])
    return tuple(data)


def load_exercises(path: str | Path | None = None) -> list[dict[str, Any]]:
    path = Path(path) if path is not None else repo_root() / "data" / "exercises.json"
    return [dict(item) for item in _load_catalog_cached(str(path))]


def load_taxonomy(path: str | Path | None = None) -> dict[str, Any]:
    path = Path(path) if path is not None else repo_root() / "data" / "taxonomy.json"
    return _read_json(path)


@lru_cache(maxsize=4)
def _load_list_cached(path_str: str, key: str) -> tuple[dict[str, Any], ...]:
    path = Path(path_str)
    if not path.exists():
        return ()
    data = _read_json(path)
    items = data.get(key, []) if isinstance(data, dict) else data
    return tuple(items)


def load_products(path: str | Path | None = None) -> list[dict[str, Any]]:
    path = Path(path) if path is not None else repo_root() / "data" / "products.json"
    return [dict(x) for x in _load_list_cached(str(path), "products")]


def load_meals(path: str | Path | None = None) -> list[dict[str, Any]]:
    path = Path(path) if path is not None else repo_root() / "data" / "meals.json"
    return [dict(x) for x in _load_list_cached(str(path), "meals")]


_FM_RE = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.S)
_H2_RE = re.compile(r"^##\s+(.+?)\s*$")


def _parse_simple_front_matter(text: str) -> tuple[dict[str, Any], str]:
    m = _FM_RE.match(text)
    if not m:
        return {}, text
    raw, body = m.group(1), m.group(2)
    fm: dict[str, Any] = {}
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key, value = key.strip(), value.strip()
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            items = [x.strip().strip('"').strip("'") for x in inner.split(",") if x.strip()]
            fm[key] = items
        else:
            fm[key] = value.strip('"').strip("'")
    return fm, body


@lru_cache(maxsize=4)
def _load_kb_chunks_cached(kb_dir_str: str) -> tuple[dict[str, Any], ...]:
    kb_dir = Path(kb_dir_str)
    if not kb_dir.exists():
        return ()
    chunks: list[dict[str, Any]] = []
    for path in sorted(kb_dir.rglob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        fm, body = _parse_simple_front_matter(path.read_text(encoding="utf-8"))
        doc_id = str(fm.get("id") or path.stem)
        title = str(fm.get("title") or doc_id)
        category = str(fm.get("category") or "")
        goals = list(fm.get("goals") or [])
        levels = list(fm.get("levels") or [])
        tags = list(fm.get("tags") or [])
        sections: list[tuple[str, str]] = []
        cur_title = "Обзор"
        cur_lines: list[str] = []
        for line in body.splitlines():
            m = _H2_RE.match(line)
            if m:
                if cur_lines:
                    sections.append((cur_title, "\n".join(cur_lines).strip()))
                cur_title, cur_lines = m.group(1), []
            else:
                cur_lines.append(line)
        if cur_lines:
            sections.append((cur_title, "\n".join(cur_lines).strip()))
        for section_title, section_body in sections:
            cleaned = "\n".join(
                ln for ln in section_body.splitlines() if not re.match(r"^#\s+", ln)
            ).strip()
            if not cleaned:
                continue
            chunks.append(
                {
                    "doc_id": doc_id,
                    "chunk_id": f"{doc_id}:{section_title}",
                    "title": title,
                    "section": section_title,
                    "category": category,
                    "goals": goals,
                    "levels": levels,
                    "tags": tags,
                    "text": f"{title} · {section_title}\n{cleaned}",
                    "source": str(path.relative_to(kb_dir.parent)),
                }
            )
    return tuple(chunks)


def load_kb_chunks(kb_dir: str | Path | None = None) -> list[dict[str, Any]]:
    kb_dir = Path(kb_dir) if kb_dir is not None else repo_root() / "data" / "kb"
    return [dict(x) for x in _load_kb_chunks_cached(str(kb_dir))]


def load_kb_ids(kb_dir: str | Path | None = None) -> list[str]:
    seen: list[str] = []
    for chunk in load_kb_chunks(kb_dir):
        doc_id = chunk["doc_id"]
        if doc_id not in seen:
            seen.append(doc_id)
    return seen
