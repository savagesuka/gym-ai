"""Локальный лексический retrieval для mock-режима K-2 и быстрых тестов.

Повторяет интерфейс и семантику фильтров R-4/R-7 без эмбеддингов и FAISS:
`find_exercises`, `find_knowledge`, `substitute_exercise`. Используется, пока
реальный RetrievalService RAG не подключён (USE_MOCKS=1), и в unit-тестах.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from .data_access import load_exercises, load_kb_chunks, load_taxonomy
from .schemas import RetrievedDoc, SearchFilters

_TOKEN_RE = re.compile(r"[а-яa-z0-9]+", re.I)
_STOPWORDS = {
    "и", "в", "во", "на", "с", "со", "про", "как", "что", "для", "по", "из", "от", "до",
    "за", "к", "ко", "о", "об", "а", "но", "или", "не", "у", "же", "ли", "бы", "при",
    "под", "над", "без", "через", "мне", "меня", "мой", "мои", "это", "мне", "нужно",
}
_DIFFICULTY_ORDER = {"beginner": 1, "intermediate": 2, "advanced": 3}
_REASON_TAGS = {
    "knee_pain": {"knee_load"},
    "lower_back_pain": {"lower_back_load"},
    "shoulder_pain": {"shoulder_overhead"},
    "wrist_pain": {"wrist_load"},
}
_KEYWORD_TAGS = (
    ("колен", "knee_load"),
    ("поясниц", "lower_back_load"),
    ("плеч", "shoulder_overhead"),
    ("запяст", "wrist_load"),
)


def _tokens(text: str) -> set[str]:
    low = (text or "").lower().replace("ё", "е")
    return {
        t for t in _TOKEN_RE.findall(low) if len(t) >= 2 and t not in _STOPWORDS
    }


def _stem(token: str) -> str:
    return token[:4] if len(token) >= 4 else token


def _token_match(tok: str, text_tokens: set[str], stems: set[str]) -> bool:
    if tok in text_tokens or _stem(tok) in stems:
        return True
    if len(tok) >= 3:
        for other in text_tokens:
            if len(other) >= 3 and (other.startswith(tok) or tok.startswith(other)):
                return True
    return False


def _match_score(query: str, text: str) -> float:
    q = _tokens(query)
    if not q:
        return 0.0
    t = _tokens(text)
    stems = {_stem(x) for x in t}
    hits = sum(1 for tok in q if _token_match(tok, t, stems))
    return hits / len(q)


def ensure_filters(filters: SearchFilters | dict[str, Any] | BaseModel | None) -> SearchFilters:
    if filters is None:
        return SearchFilters()
    if isinstance(filters, SearchFilters):
        return filters
    if isinstance(filters, BaseModel):
        return SearchFilters(**filters.model_dump())
    if isinstance(filters, dict):
        return SearchFilters(**filters)
    raise TypeError(f"Unsupported filters type: {type(filters)!r}")


def _exercise_card_text(e: dict[str, Any]) -> str:
    aliases = ", ".join(e.get("aliases") or [])
    return (
        f"Упражнение: {e.get('name_ru', '')} ({aliases}). "
        f"Мышцы: {', '.join(e.get('primary_muscles') or [])}; "
        f"{', '.join(e.get('secondary_muscles') or [])}. "
        f"Оборудование: {', '.join(e.get('equipment') or [])}. "
        f"Паттерн: {e.get('movement_pattern', '')}. Сложность: {e.get('difficulty', '')}. "
        f"Техника: {' '.join(e.get('technique') or [])}. "
        f"Ошибки: {' '.join(e.get('mistakes') or [])}. "
        f"Противопоказания/нагрузка: {', '.join(e.get('contraindications') or []) or 'нет'}."
    )


def _exercise_passes(e: dict[str, Any], f: SearchFilters) -> bool:
    if f.exclude_ids and e["id"] in f.exclude_ids:
        return False
    if f.include_muscles:
        muscles = set(e.get("primary_muscles") or []) | set(e.get("secondary_muscles") or [])
        if not muscles & set(f.include_muscles):
            return False
    if f.exclude_muscles and set(e.get("primary_muscles") or []) & set(f.exclude_muscles):
        return False
    allowed = set(f.include_equipment)
    if not allowed and f.home_context:
        allowed = {"home_basic", "bodyweight"}
    if allowed:
        allowed |= {"bodyweight"}
        if not set(e.get("equipment") or []) <= allowed:
            return False
    if f.exclude_equipment and set(e.get("equipment") or []) & set(f.exclude_equipment):
        return False
    if f.exclude_load_tags and set(e.get("contraindications") or []) & set(f.exclude_load_tags):
        return False
    if f.difficulty_max:
        if _DIFFICULTY_ORDER.get(e.get("difficulty", "beginner"), 1) > _DIFFICULTY_ORDER.get(
            f.difficulty_max, 3
        ):
            return False
    return True


def _kb_passes(chunk: dict[str, Any], f: SearchFilters) -> bool:
    if f.category and chunk.get("category") != f.category:
        return False
    if f.goals and chunk.get("goals") and not (set(chunk["goals"]) & set(f.goals)):
        return False
    if f.levels and chunk.get("levels") and not (set(chunk["levels"]) & set(f.levels)):
        return False
    return True


class LocalRetrieval:
    """Лексический поиск по каталогу упражнений и KB (mock-реализация R-7)."""

    is_local_mock = True

    def __init__(
        self,
        exercises_path: str | Path | None = None,
        kb_dir: str | Path | None = None,
    ) -> None:
        if kb_dir is None and exercises_path is not None:
            sibling = Path(exercises_path).parent / "kb"
            if sibling.is_dir():
                kb_dir = sibling
        self.exercises = load_exercises(exercises_path)
        self.by_id = {e["id"]: e for e in self.exercises}
        self.kb_chunks = load_kb_chunks(kb_dir)
        self.taxonomy = load_taxonomy()
        self._ex_text = {e["id"]: _exercise_card_text(e) for e in self.exercises}
        self._kb_text = {i: " ".join([c["title"], c["section"], " ".join(c["tags"]), c["text"]]) for i, c in enumerate(self.kb_chunks)}

    # --- exercises ------------------------------------------------------
    def find_exercises(
        self,
        query: str,
        filters: SearchFilters | dict[str, Any] | None = None,
        k: int = 5,
    ) -> list[RetrievedDoc]:
        f = ensure_filters(filters)
        ranked: list[tuple[float, dict[str, Any]]] = []
        for e in self.exercises:
            if not _exercise_passes(e, f):
                continue
            score = _match_score(query, self._ex_text[e["id"]] + " " + " ".join(e.get("aliases") or []))
            if e["id"] in f.prefer_ids:
                score += 0.5
            if e["id"] in f.family_ids:
                score += 0.2
            ranked.append((score, e))
        ranked.sort(key=lambda item: (-item[0], item[1]["id"]))
        docs: list[RetrievedDoc] = []
        for score, e in ranked[: max(0, k)]:
            meta = dict(e)
            meta["exercise_id"] = e["id"]
            meta["load_tags"] = list(e.get("contraindications") or [])
            docs.append(
                RetrievedDoc(
                    id=e["id"],
                    kind="exercise",
                    title=str(e.get("name_ru") or e["id"]),
                    text=self._ex_text[e["id"]],
                    score=round(float(score), 4),
                    metadata=meta,
                    source=f"exercises.json#{e['id']}",
                )
            )
        return docs

    # --- knowledge ------------------------------------------------------
    def find_knowledge(
        self,
        query: str,
        filters: SearchFilters | dict[str, Any] | None = None,
        k: int = 5,
    ) -> list[RetrievedDoc]:
        f = ensure_filters(filters)
        ranked: list[tuple[float, int, dict[str, Any]]] = []
        for idx, chunk in enumerate(self.kb_chunks):
            if not _kb_passes(chunk, f):
                continue
            score = _match_score(query, self._kb_text[idx]) + 0.5 * _match_score(query, chunk["title"])
            if score > 0:
                ranked.append((score, idx, chunk))
        ranked.sort(key=lambda item: (-item[0], item[2]["doc_id"], item[1]))
        docs: list[RetrievedDoc] = []
        seen: set[str] = set()
        for score, _idx, chunk in ranked:
            doc_id = chunk["doc_id"]
            if doc_id in seen:
                continue
            seen.add(doc_id)
            docs.append(
                RetrievedDoc(
                    id=doc_id,
                    kind="knowledge",
                    title=chunk["title"],
                    text=chunk["text"],
                    score=round(float(score), 4),
                    metadata={
                        "doc_id": doc_id,
                        "chunk_id": chunk["chunk_id"],
                        "title": chunk["title"],
                        "section": chunk["section"],
                        "category": chunk["category"],
                        "goals": chunk["goals"],
                        "levels": chunk["levels"],
                        "tags": chunk["tags"],
                    },
                    source=chunk["source"],
                )
            )
            if len(docs) >= max(0, k):
                break
        return docs

    # --- substitute -----------------------------------------------------
    def substitute_exercise(
        self,
        exercise_id: str,
        reason: str,
        constraints: SearchFilters | dict[str, Any] | None = None,
        k: int = 3,
    ) -> list[RetrievedDoc]:
        f = ensure_filters(constraints)
        original = self.by_id.get(exercise_id)
        banned: set[str] = set(f.exclude_load_tags)
        reason_norm = (reason or "").lower()
        for key, tags in _REASON_TAGS.items():
            if key in reason_norm:
                banned |= tags
        for keyword, tag in _KEYWORD_TAGS:
            if keyword in reason_norm:
                banned.add(tag)

        allowed_eq: set[str] | None = None
        if f.include_equipment or f.home_context:
            allowed_eq = set(f.include_equipment)
            if not allowed_eq and f.home_context:
                allowed_eq = {"home_basic", "bodyweight"}
            allowed_eq |= {"bodyweight"}

        def base_ok(e: dict[str, Any]) -> bool:
            if original is not None and e["id"] == original["id"]:
                return False
            if e["id"] in f.exclude_ids:
                return False
            if banned and set(e.get("contraindications") or []) & banned:
                return False
            if allowed_eq is not None and not set(e.get("equipment") or []) <= allowed_eq:
                return False
            if f.exclude_equipment and set(e.get("equipment") or []) & set(f.exclude_equipment):
                return False
            return True

        primary = set(original.get("primary_muscles") or []) if original else set()
        pattern = original.get("movement_pattern") if original else None
        original_text = self._ex_text.get(exercise_id, "")

        def collect(require_similar: bool) -> list[tuple[float, dict[str, Any]]]:
            pool: list[tuple[float, dict[str, Any]]] = []
            for e in self.exercises:
                if not base_ok(e):
                    continue
                same_pattern = bool(pattern and e.get("movement_pattern") == pattern)
                shared = primary & set(e.get("primary_muscles") or [])
                if require_similar and original is not None and not (same_pattern or shared):
                    continue
                sim = _match_score(original_text, self._ex_text[e["id"]]) if original else 0.0
                jac = len(shared) / len(primary | set(e.get("primary_muscles") or [])) if original else 0.0
                same_eq = 1.0 if original and e.get("equipment") == original.get("equipment") else 0.0
                score = 0.6 * sim + 0.3 * jac + 0.1 * same_eq
                pool.append((score, e))
            pool.sort(key=lambda item: (-item[0], item[1]["id"]))
            return pool

        pool = collect(True)
        if not pool:
            pool = collect(False)
        docs: list[RetrievedDoc] = []
        for score, e in pool[: max(0, k)]:
            if banned:
                safety = "не нагружает: " + ", ".join(sorted(banned))
            else:
                safety = "подходит по ограничениям"
            why = (
                f"Замена для «{original['name_ru'] if original else exercise_id}»: "
                f"{safety}; оборудование: {', '.join(e.get('equipment') or [])}."
            )
            meta = dict(e)
            meta["exercise_id"] = e["id"]
            meta["load_tags"] = list(e.get("contraindications") or [])
            meta["why"] = why
            docs.append(
                RetrievedDoc(
                    id=e["id"],
                    kind="exercise",
                    title=str(e.get("name_ru") or e["id"]),
                    text=self._ex_text[e["id"]],
                    score=round(float(score), 4),
                    metadata=meta,
                    source=f"exercises.json#{e['id']}",
                )
            )
        return docs
