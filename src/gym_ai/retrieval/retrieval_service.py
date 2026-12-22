"""Сервисный фасад retrieval для агента (R-7)."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from .config import RetrievalConfig
from .models import RetrievedDoc, SearchFilters, ensure_filters
from .query_understanding import normalize
from .retriever import HOME_EQUIPMENT, Retriever, _expand_equipment

_REPO_ROOT = Path(__file__).resolve().parents[3]
_REASON_TAGS = {
    "knee_pain": ["knee_load"],
    "lower_back_pain": ["lower_back_load"],
    "shoulder_pain": ["shoulder_overhead"],
    "wrist_pain": ["wrist_load"],
    "equipment": [],
}
_MUSCLE_NAMES_RU = {
    "chest": "грудь",
    "back_lats": "широчайшие",
    "back_upper": "верх спины",
    "lower_back": "поясница",
    "quads": "квадрицепсы",
    "hamstrings": "бицепсы бедер",
    "glutes": "ягодицы",
    "calves": "икры",
    "shoulders_front": "передние дельты",
    "shoulders_side": "средние дельты",
    "shoulders_rear": "задние дельты",
    "biceps": "бицепсы",
    "triceps": "трицепсы",
    "forearms": "предплечья",
    "abs": "пресс",
    "obliques": "косые мышцы",
}
_EQUIPMENT_NAMES_RU = {
    "barbell": "штанга",
    "dumbbell": "гантели",
    "machine": "тренажёр",
    "cable": "блок",
    "bodyweight": "свой вес",
    "kettlebell": "гиря",
    "bands": "резинки",
    "pullup_bar": "турник",
    "bench": "скамья",
}
_TAG_RU = {
    "knee_load": "не нагружает колено",
    "lower_back_load": "не нагружает поясницу",
    "shoulder_overhead": "без жимов над головой",
    "wrist_load": "не нагружает запястья",
    "high_impact": "без ударной нагрузки",
}


class RetrievalService:
    """Фасад find_exercises / find_knowledge / substitute_exercise."""

    def __init__(
        self,
        index_dir: str | Path | None = None,
        retriever: Retriever | None = None,
        config: RetrievalConfig | None = None,
    ) -> None:
        self.config = config or RetrievalConfig.from_env()
        if retriever is None:
            idx = index_dir or os.getenv("INDEX_DIR") or "artifacts/index"
            retriever = Retriever(index_dir=idx, config=self.config)
        self.retriever = retriever
        self.embedder = retriever.embedder
        self.exercises = _load_exercises_catalog()
        self._taxonomy = _load_taxonomy()

    # --- queries ---------------------------------------------------------
    def _search(
        self,
        query: str,
        filters: SearchFilters | dict[str, Any] | None,
        k: int,
        kind: str,
    ) -> list[RetrievedDoc]:
        clean, detected, meta = normalize(query, filters)
        if kind == "auto":
            kind = meta.get("kind", "all")
        return self.retriever.search_with_fallback(clean, k=k, filters=detected, kind=kind)

    def find_exercises(
        self,
        query: str,
        filters: SearchFilters | dict[str, Any] | None = None,
        k: int = 5,
    ) -> list[RetrievedDoc]:
        return self._search(query, filters, k, kind="exercise")

    def find_knowledge(
        self,
        query: str,
        filters: SearchFilters | dict[str, Any] | None = None,
        k: int = 5,
    ) -> list[RetrievedDoc]:
        return self._search(query, filters, k, kind="knowledge")

    def find_all(
        self,
        query: str,
        filters: SearchFilters | dict[str, Any] | None = None,
        k: int = 5,
    ) -> list[RetrievedDoc]:
        """Смешанный поиск (используется eval и агентом при неясном intent)."""
        return self._search(query, filters, k, kind="auto")

    # --- substitute ------------------------------------------------------
    def substitute_exercise(
        self,
        exercise_id: str,
        reason: str,
        constraints: SearchFilters | dict[str, Any] | None = None,
        k: int = 3,
    ) -> list[RetrievedDoc]:
        """Подбор замены упражнению (R-7): reason → исключаемые теги, скор 0.6/0.3/0.1."""
        constraints_obj = ensure_filters(constraints)
        reason_norm = (reason or "").lower()
        banned_tags: set[str] = set(constraints_obj.exclude_load_tags)
        if reason_norm in _REASON_TAGS:
            banned_tags |= set(_REASON_TAGS[reason_norm])
        else:
            for key, tags in _REASON_TAGS.items():
                if key.replace("_", " ") in reason_norm or key in reason_norm:
                    banned_tags |= set(tags)
        if "колен" in reason_norm:
            banned_tags.add("knee_load")
        if "поясниц" in reason_norm or "низ спины" in reason_norm:
            banned_tags.add("lower_back_load")
        if "плеч" in reason_norm:
            banned_tags.add("shoulder_overhead")
        if "запяст" in reason_norm:
            banned_tags.add("wrist_load")

        source = self.exercises.get(exercise_id)
        source_doc = self.retriever.get_exercise_doc(exercise_id)
        if source is None and source_doc is not None:
            source = {
                "id": exercise_id,
                "name_ru": source_doc["title"],
                "primary_muscles": source_doc["metadata"].get("primary_muscles", []),
                "secondary_muscles": source_doc["metadata"].get("secondary_muscles", []),
                "equipment": source_doc["metadata"].get("equipment", []),
                "movement_pattern": source_doc["metadata"].get("movement_pattern", ""),
                "contraindications": source_doc["metadata"].get("load_tags", []),
            }
        if source is None:
            return []

        source_primary = set(source.get("primary_muscles") or [])
        source_equipment = set(source.get("equipment") or [])
        source_pattern = source.get("movement_pattern", "")

        # Доступное оборудование: из constraints, иначе без ограничения.
        allowed_equipment_raw = list(constraints_obj.include_equipment or [])
        if allowed_equipment_raw:
            allowed_equipment = _expand_equipment(allowed_equipment_raw) | {"bodyweight"}
        elif constraints_obj.home_context:
            allowed_equipment = HOME_EQUIPMENT
        else:
            allowed_equipment = None

        candidates: list[dict[str, Any]] = []
        for ex_id, ex in self.exercises.items():
            if ex_id == exercise_id:
                continue
            meta = {
                "primary_muscles": set(ex.get("primary_muscles") or []),
                "equipment": set(ex.get("equipment") or []),
                "load_tags": set(ex.get("contraindications") or []),
                "movement_pattern": ex.get("movement_pattern", ""),
            }
            if banned_tags and meta["load_tags"] & banned_tags:
                continue
            if allowed_equipment is not None and not meta["equipment"] <= allowed_equipment:
                continue
            if meta["equipment"] & set(constraints_obj.exclude_equipment or []):
                continue
            if constraints_obj.exclude_muscles and meta["primary_muscles"] & set(
                constraints_obj.exclude_muscles
            ):
                continue
            same_pattern = meta["movement_pattern"] == source_pattern
            shared_primary = bool(meta["primary_muscles"] & source_primary)
            if not (same_pattern or shared_primary):
                continue
            candidates.append(ex)

        if not candidates:
            return []

        # Эмбеддинги: исходное упражнение и кандидаты
        from .chunker import exercise_document

        source_text = exercise_document(source)["text"]
        cand_texts = [exercise_document(ex)["text"] for ex in candidates]
        vecs = self.embedder.encode_documents([source_text] + cand_texts)
        source_vec = vecs[0]
        cand_vecs = vecs[1:]

        scored: list[tuple[dict[str, Any], float]] = []
        for ex, cvec in zip(candidates, cand_vecs):
            cosine = float(np.dot(source_vec, cvec))
            c_primary = set(ex.get("primary_muscles") or [])
            union = source_primary | c_primary
            jaccard = len(source_primary & c_primary) / len(union) if union else 0.0
            same_eq = 1.0 if set(ex.get("equipment") or []) == source_equipment else 0.0
            score = 0.6 * cosine + 0.3 * jaccard + 0.1 * same_eq
            scored.append((ex, score))
        scored.sort(key=lambda item: item[1], reverse=True)

        results: list[RetrievedDoc] = []
        for ex, score in scored[:k]:
            ex_id = str(ex["id"])
            meta = {
                "exercise_id": ex_id,
                "primary_muscles": list(ex.get("primary_muscles") or []),
                "secondary_muscles": list(ex.get("secondary_muscles") or []),
                "equipment": list(ex.get("equipment") or []),
                "movement_pattern": ex.get("movement_pattern", ""),
                "difficulty": ex.get("difficulty", ""),
                "load_tags": list(ex.get("contraindications") or []),
                "why": self._why_text(source, ex, banned_tags, allowed_equipment),
            }
            results.append(
                RetrievedDoc(
                    id=ex_id,
                    kind="exercise",
                    title=str(ex.get("name_ru") or ex_id),
                    text=exercise_document(ex)["text"],
                    score=float(score),
                    metadata=meta,
                    source=f"exercises.json#{ex_id}",
                )
            )
        return results

    def _why_text(
        self,
        source: dict[str, Any],
        candidate: dict[str, Any],
        banned_tags: set[str],
        allowed_equipment: set[str] | None,
    ) -> str:
        source_primary = set(source.get("primary_muscles") or [])
        cand_primary = set(candidate.get("primary_muscles") or [])
        shared = sorted(cand_primary & source_primary)
        parts: list[str] = []
        if shared:
            names = ", ".join(_MUSCLE_NAMES_RU.get(m, m) for m in shared)
            parts.append(f"та же группа мышц: {names}")
        elif candidate.get("movement_pattern") == source.get("movement_pattern"):
            parts.append("тот же паттерн движения")
        if banned_tags:
            blocked = "; ".join(_TAG_RU.get(t, t) for t in sorted(banned_tags))
            parts.append(blocked)
        eq = candidate.get("equipment") or []
        if allowed_equipment is not None:
            eq_names = ", ".join(_EQUIPMENT_NAMES_RU.get(e, e) for e in eq)
            parts.append(f"доступно: {eq_names}")
        elif eq:
            eq_names = ", ".join(_EQUIPMENT_NAMES_RU.get(e, e) for e in eq)
            parts.append(f"оборудование: {eq_names}")
        return "; ".join(parts) if parts else "подходящая замена по мышцам и оборудованию"


@lru_cache(maxsize=1)
def _load_exercises_catalog() -> dict[str, dict[str, Any]]:
    candidates: list[Path] = []
    env_path = os.getenv("EXERCISES_PATH", "").strip()
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend([_REPO_ROOT / "data" / "exercises.json", Path("data/exercises.json")])
    for candidate in candidates:
        if candidate.exists():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data = data.get("exercises", [])
            return {str(ex["id"]): ex for ex in data}
    return {}


@lru_cache(maxsize=1)
def _load_taxonomy() -> dict[str, Any]:
    path = _REPO_ROOT / "data" / "taxonomy.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


@lru_cache(maxsize=4)
def get_service(index_dir: str | Path | None = None) -> RetrievalService:
    """Возвращает закэшированный сервис (модель и индекс грузятся один раз)."""
    return RetrievalService(index_dir=index_dir)
