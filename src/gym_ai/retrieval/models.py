"""Локальные контрактные модели retrieval-слоя.

Повторяют поля RetrievedDoc и SearchFilters из K-2 (schemas.py). Если общий
пакет gym_ai.schemas появится, сервисный слой может принимать его объекты:
все функции читают поля через геттеры и поддерживают dict/BaseModel.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RetrievedDoc(BaseModel):
    """Документ, возвращённый retriever'ом (контракт K-2)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    kind: Literal["exercise", "knowledge", "meal"]
    title: str
    text: str
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)
    source: str = ""


class SearchFilters(BaseModel):
    """Фильтры поиска (семантика R-4)."""

    model_config = ConfigDict(extra="ignore")

    include_muscles: list[str] = Field(default_factory=list)
    exclude_muscles: list[str] = Field(default_factory=list)
    include_equipment: list[str] = Field(default_factory=list)
    exclude_equipment: list[str] = Field(default_factory=list)
    exclude_load_tags: list[str] = Field(default_factory=list)
    difficulty_max: str | None = None
    category: str | None = None
    goals: list[str] = Field(default_factory=list)
    levels: list[str] = Field(default_factory=list)
    home_context: bool = False
    # Расширения контракта (обратно совместимые): приоритет/исключение id.
    prefer_ids: list[str] = Field(default_factory=list)
    family_ids: list[str] = Field(default_factory=list)
    exclude_ids: list[str] = Field(default_factory=list)


def ensure_filters(filters: SearchFilters | dict[str, Any] | None) -> SearchFilters:
    """Приводит dict/None/объект к SearchFilters."""
    if filters is None:
        return SearchFilters()
    if isinstance(filters, SearchFilters):
        return filters
    if isinstance(filters, BaseModel):
        return SearchFilters(**filters.model_dump())
    if isinstance(filters, dict):
        return SearchFilters(**filters)
    raise TypeError(f"Unsupported filters type: {type(filters)!r}")
