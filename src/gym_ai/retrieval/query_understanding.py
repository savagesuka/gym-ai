"""Понимание запроса: сленг, фильтры, негации (R-6)."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .models import SearchFilters

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DATA_DIR = _REPO_ROOT / "data"
_NEGATION_RE = re.compile(r"(?:^|\W)(без|нет|не\s+использ\w*|не\s+нуж\w*|кроме|исключ\w*)\s+(?:\w+\s+){0,2}$")
_CLAUSE_SPLIT_RE = re.compile(r"[.,;!?\n]+")

MUSCLE_NAMES_RU = {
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
EQUIPMENT_NAMES_RU = {
    "barbell": "штанга",
    "dumbbell": "гантели",
    "machine": "тренажер",
    "cable": "блок",
    "bodyweight": "свой вес",
    "kettlebell": "гиря",
    "bands": "резинки",
    "pullup_bar": "турник",
    "bench": "скамья",
}
GOAL_NAMES_RU = {"cut": "похудение", "maintain": "поддержание", "bulk": "набор массы"}


def _norm(text: str) -> str:
    return (text or "").lower().replace("ё", "е")


def _default_path(name: str) -> Path:
    p = _DATA_DIR / name
    if p.exists():
        return p
    return Path(name)


@lru_cache(maxsize=1)
def _load_synonyms(path: str | None = None) -> dict[str, Any]:
    p = Path(path) if path else _default_path("synonyms_ru.json")
    return json.loads(p.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _load_exercises(path: str | None = None) -> dict[str, dict[str, Any]]:
    p = Path(path) if path else _default_path("exercises.json")
    data = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("exercises", [])
    return {str(ex["id"]): ex for ex in data}


def _term_entries(syn: dict[str, Any]) -> list[tuple[str, str, list[str]]]:
    entries: list[tuple[str, str, list[str]]] = []
    for item in syn.get("query_terms", []):
        term = _norm(item["term"])
        if not term:
            continue
        entries.append((term, item.get("kind", ""), list(item.get("canonical") or [])))
    entries.sort(key=lambda e: len(e[0]), reverse=True)
    return entries


def _alias_entries(syn: dict[str, Any]) -> list[tuple[str, str]]:
    entries = [(_norm(a["alias"]), str(a["exercise_id"])) for a in syn.get("exercise_aliases", [])]
    entries.sort(key=lambda e: len(e[0]), reverse=True)
    return entries


def _negated(text: str, start: int) -> bool:
    window = text[max(0, start - 40) : start]
    window = _CLAUSE_SPLIT_RE.split(window)[-1]
    return bool(_NEGATION_RE.search(window + " "))


def _word_pattern(word: str) -> str:
    if len(word) >= 4 and word[-2:] in {"ье", "ья", "ьи", "ьё", "ая", "яя", "ое", "ее", "ые", "ие", "ую", "юю"}:
        word = word[:-2]
    elif len(word) >= 4 and word[-1] in "аяоеуюыийь":
        word = word[:-1]
    if len(word) >= 3 and word.endswith("ок"):
        # белок → белка, замок → замка
        return re.escape(word[:-2]) + r"(?:ок|к)[а-яa-z0-9]{0,4}"
    if len(word) >= 3:
        return re.escape(word) + r"[а-яa-z0-9]{0,4}"
    return re.escape(word)


def _flex_pattern(term: str) -> str:
    """Шаблон с русскими окончаниями для каждого слова термина."""
    words = term.split()
    parts = [_word_pattern(word) for word in words]
    return r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)"


def _overlaps(span: tuple[int, int], used: list[tuple[int, int, str]], kind: str) -> bool:
    for s, e, used_kind in used:
        if span[1] <= s or span[0] >= e:
            continue
        # "боль в пояснице" (load_tag) не должна съедать мышцу "поясница"
        if used_kind == "load_tag" and kind == "muscle":
            continue
        return True
    return False


def _find_terms(text: str, entries: list[tuple[str, Any, Any]], used: list[tuple[int, int, str]]):
    """Совпадения с русскими словоформами: сначала точные формы, затем гибкие."""
    matches = []
    # Pass 1: точные границы слов (приоритет: "банки" != "банка", "румынка" и т.п.)
    for entry in entries:
        term, kind = entry[0], entry[1]
        pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
        for m in re.finditer(pattern, text):
            span = (m.start(), m.end())
            if _overlaps(span, used, kind):
                continue
            used.append((span[0], span[1], kind))
            matches.append((span[0], span[1], entry))
    # Pass 2: гибкие словоформы для оставшихся фрагментов
    for entry in entries:
        term, kind = entry[0], entry[1]
        pattern = _flex_pattern(term)
        for m in re.finditer(pattern, text):
            span = (m.start(), m.end())
            if _overlaps(span, used, kind):
                continue
            used.append((span[0], span[1], kind))
            matches.append((span[0], span[1], entry))
    matches.sort(key=lambda m: m[0])
    return matches


def _merge_unique(base: list[str], extra: list[str]) -> list[str]:
    out = list(base)
    for item in extra:
        if item and item not in out:
            out.append(item)
    return out


_EX_PATTERNS = [
    r"упражнен",
    r"(?:на|про|рас)?кач(?:ать|аться|ивать)",
    r"техник",
    r"как\s+делать",
    r"как\s+правильно\s+выполнять",
    r"какие\s+мышцы\s+работают",
    r"замени(?:ть|ть|ть)|замена|замену",
    r"\bмахи\b",
]
_KNOW_PATTERNS = [
    r"что\s+такое",
    r"сколько",
    r"программа",
    r"тренировк",
    r"как\s+питаться",
    r"как\s+готовить",
    r"как\s+наладить",
    r"как\s+похудеть",
    r"как\s+набрать",
    r"как\s+поддерживать",
    r"как\s+прогрессировать",
    r"правильно\s+дышать",
    r"нужна\s+ли",
    r"\bкогда\b",
    r"что\s+делать",
    r"можно\s+ли",
    r"можно\s+или\s+нет",
    r"вес\s+не\s+растет",
    r"почему",
    r"зачем",
    r"заболел",
    r"температур",
    r"простуд",
]


def _detect_kind(query: str, filters: SearchFilters, meta: dict[str, Any]) -> str:
    """Определяет intent: exercise | knowledge | all по маркерам запроса."""
    has_ex = any(re.search(p, query) for p in _EX_PATTERNS)
    has_know = any(re.search(p, query) for p in _KNOW_PATTERNS)
    pain = bool(meta.get("pain_detected"))
    if has_ex and has_know:
        return "all" if pain else "knowledge"
    if has_ex:
        return "all" if pain else "exercise"
    if has_know:
        return "knowledge"
    if pain:
        return "knowledge"
    if filters.include_muscles or filters.include_equipment:
        return "exercise"
    return "all"


def normalize(
    text: str,
    filters: SearchFilters | dict[str, Any] | None = None,
    synonyms_path: str | None = None,
    exercises_path: str | None = None,
) -> tuple[str, SearchFilters, dict[str, Any]]:
    """Нормализует запрос, извлекает фильтры и расширяет каноническими терминами."""
    original = _norm(text)
    syn = _load_synonyms(synonyms_path)
    exercises = _load_exercises(exercises_path)

    detected = SearchFilters()
    meta: dict[str, Any] = {
        "original_query": original,
        "expansions": [],
        "pain_detected": False,
        "exercise_hints": [],
        "kb_topics": [],
        "tags": [],
        "difficulty": None,
        "only_equipment": False,
        "slang_matches": [],
    }
    expansions: list[str] = []

    pain_cue = bool(re.search(r"(?<!\w)бол(?:ит|ят|и|ь|езн)\w*|травм|поврежд|защем", original))
    neg_cue = bool(re.search(r"(?<!\w)(?:без|нет|не\s+использ\w*|не\s+нуж\w*|кроме|исключ\w*)", original))

    used: list[tuple[int, int, str]] = []
    for start, end, (term, kind, canonical) in _find_terms(original, _term_entries(syn), used):
        neg = _negated(original, start)
        clause_start = max(original.rfind(".", 0, start), original.rfind(",", 0, start)) + 1
        clause = original[clause_start:end]
        only = "только" in clause or "лишь" in clause

        if kind == "muscle":
            detected.include_muscles = _merge_unique(detected.include_muscles, canonical)
            expansions.extend(MUSCLE_NAMES_RU.get(c, c) for c in canonical)
            expansions.extend(canonical)
        elif kind == "equipment":
            if neg:
                if canonical == ["bodyweight"]:
                    detected.include_equipment = _merge_unique(detected.include_equipment, canonical)
                else:
                    detected.exclude_equipment = _merge_unique(detected.exclude_equipment, canonical)
            else:
                detected.include_equipment = _merge_unique(detected.include_equipment, canonical)
                if only:
                    meta["only_equipment"] = True
            expansions.extend(EQUIPMENT_NAMES_RU.get(c, c) for c in canonical)
            expansions.extend(canonical)
        elif kind == "goal":
            detected.goals = _merge_unique(detected.goals, canonical)
            expansions.extend(GOAL_NAMES_RU.get(c, c) for c in canonical)
            expansions.extend(canonical)
        elif kind == "load_tag":
            if pain_cue or neg_cue:
                detected.exclude_load_tags = _merge_unique(detected.exclude_load_tags, canonical)
            expansions.extend(canonical)
        elif kind == "pattern":
            expansions.extend(canonical)
        elif kind == "kb_topic":
            meta["kb_topics"] = _merge_unique(meta["kb_topics"], canonical)
            expansions.extend(c.replace("_", " ") for c in canonical)
        elif kind == "tag":
            meta["tags"] = _merge_unique(meta["tags"], canonical)
            expansions.extend(canonical)
        if term != _norm(term):
            meta["slang_matches"].append(term)

    # Алиасы упражнений: "румынка", "болгарка", "молотки" и т.п.
    is_substitution = bool(re.search(r"замен", original))
    alias_used: list[tuple[int, int, str]] = []
    hinted_exercises: list[dict[str, Any]] = []
    for start, end, (alias, ex_id) in _find_terms(original, _alias_entries(syn), alias_used):
        meta["exercise_hints"] = _merge_unique(meta["exercise_hints"], [ex_id])
        meta["slang_matches"].append(alias)
        ex = exercises.get(ex_id)
        if ex:
            hinted_exercises.append(ex)
            expansions.append(str(ex.get("name_ru", "")))
            expansions.extend(MUSCLE_NAMES_RU.get(m, m) for m in ex.get("primary_muscles", []))
            expansions.extend(ex.get("primary_muscles", []))
            if not is_substitution:
                expansions.extend(EQUIPMENT_NAMES_RU.get(e, e) for e in ex.get("equipment", []))
                expansions.extend(ex.get("equipment", []))
            for sub_id in ex.get("substitutes", [])[:4]:
                sub = exercises.get(sub_id)
                if sub:
                    expansions.append(str(sub.get("name_ru", sub_id)))
                    expansions.extend(sub.get("primary_muscles", []))

    # Регулярные правила R-6 (травмы/негации/уровень/боль/цели)
    if (pain_cue or neg_cue) and re.search(r"колен", original):
        detected.exclude_load_tags = _merge_unique(detected.exclude_load_tags, ["knee_load"])
    if (pain_cue or neg_cue) and re.search(r"поясниц|низ\s+спин", original):
        detected.exclude_load_tags = _merge_unique(detected.exclude_load_tags, ["lower_back_load"])
    if (pain_cue or neg_cue) and re.search(r"запяст", original):
        detected.exclude_load_tags = _merge_unique(detected.exclude_load_tags, ["wrist_load"])
    if pain_cue and re.search(r"плеч", original) and re.search(r"над\s+головой|жим\s+стоя|боль\s+в\s+плеч", original):
        detected.exclude_load_tags = _merge_unique(detected.exclude_load_tags, ["shoulder_overhead"])
    if re.search(r"без\s+(?:жим\w*\s+)?над\s+головой|без\s+жим\w*\s+стоя", original):
        detected.exclude_load_tags = _merge_unique(detected.exclude_load_tags, ["shoulder_overhead"])
    if re.search(r"без\s+\w*\s*прыжк|без\s+прыжк", original):
        detected.exclude_load_tags = _merge_unique(detected.exclude_load_tags, ["high_impact"])
    if pain_cue:
        meta["pain_detected"] = True
    if re.search(r"без\s+железа", original):
        detected.exclude_equipment = _merge_unique(
            detected.exclude_equipment, ["barbell", "dumbbell", "machine", "cable", "kettlebell"]
        )
        meta["only_equipment"] = True
    if re.search(r"\bдома\b|\bдом\b|домашн", original):
        detected.home_context = True

    # Уровень сложности
    if re.search(r"нович|начинающ|для\s+начинающих", original):
        meta["difficulty"] = "beginner"
    elif re.search(r"средн\w*\s+уров|для\s+продолжающих", original):
        meta["difficulty"] = "intermediate"
    elif re.search(r"продвинут|для\s+опытных", original):
        meta["difficulty"] = "advanced"
    if meta["difficulty"]:
        detected.difficulty_max = meta["difficulty"]
        detected.levels = [meta["difficulty"]]
        expansions.append(meta["difficulty"])

    # Замена упражнения: ищем альтернативы на те же мышцы, исключая исходное
    if is_substitution and hinted_exercises:
        for ex in hinted_exercises:
            detected.exclude_ids = _merge_unique(detected.exclude_ids, [str(ex["id"])])
            detected.include_muscles = _merge_unique(
                detected.include_muscles,
                list(ex.get("primary_muscles") or []),
            )
            if ex.get("movement_pattern"):
                expansions.append(str(ex["movement_pattern"]))
    elif hinted_exercises:
        # Общий запрос об упражнении: приоритет самому упражнению, его заменам
        # и родственным вариантам (тот же паттерн / общая основная мышца).
        prefer_list = list(meta["exercise_hints"])
        family_list: list[str] = []
        for ex in hinted_exercises:
            prefer_list.extend(str(s) for s in (ex.get("substitutes") or [])[:4])
            ex_primary = set(ex.get("primary_muscles") or [])
            ex_pattern = ex.get("movement_pattern")
            for other_id, other in exercises.items():
                if other_id == ex.get("id"):
                    continue
                other_primary = set(other.get("primary_muscles") or [])
                same_pattern = bool(ex_pattern) and other.get("movement_pattern") == ex_pattern
                if same_pattern or (ex_primary & other_primary):
                    family_list.append(other_id)
        detected.prefer_ids = _merge_unique(detected.prefer_ids, prefer_list)
        detected.family_ids = _merge_unique(detected.family_ids, family_list)

    # "только на тренажёрах" — include только machine (без bodyweight-добавки в фильтре
    # bodyweight всё равно допускается по R-4; это ожидаемо).
    if "только" in original and not detected.include_equipment and not detected.include_muscles:
        # если в запросе нет явного оборудования, "только" не превращаем в фильтр
        pass

    # Явные фильтры имеют приоритет, детектированные заполняют пустые поля;
    # жёсткие исключения объединяются.
    explicit = (
        filters
        if isinstance(filters, SearchFilters)
        else SearchFilters(**(filters or {}))
    )
    if explicit.include_muscles:
        detected.include_muscles = list(explicit.include_muscles)
    if explicit.include_equipment:
        detected.include_equipment = list(explicit.include_equipment)
    if explicit.exclude_muscles:
        detected.exclude_muscles = _merge_unique(list(explicit.exclude_muscles), detected.exclude_muscles)
    detected.exclude_equipment = _merge_unique(
        list(explicit.exclude_equipment), detected.exclude_equipment
    )
    detected.exclude_load_tags = _merge_unique(
        list(explicit.exclude_load_tags), detected.exclude_load_tags
    )
    if explicit.difficulty_max:
        detected.difficulty_max = explicit.difficulty_max
    if explicit.category:
        detected.category = explicit.category
    if explicit.goals:
        detected.goals = list(explicit.goals)
    if explicit.levels:
        detected.levels = list(explicit.levels)
    if explicit.home_context:
        detected.home_context = True
    if explicit.prefer_ids:
        detected.prefer_ids = _merge_unique(list(explicit.prefer_ids), detected.prefer_ids)
    if explicit.exclude_ids:
        detected.exclude_ids = _merge_unique(list(explicit.exclude_ids), detected.exclude_ids)
    if explicit.exclude_ids:
        detected.exclude_ids = _merge_unique(detected.exclude_ids, list(explicit.exclude_ids))

    meta["kind"] = _detect_kind(original, detected, meta)
    # Вопрос "можно ли ..." — обычно вопрос к базе знаний
    if re.search(r"можно\s+ли", original):
        meta["kind"] = "knowledge"

    # clean_query = нормализованный исходный текст + канонические расширения
    clean = original
    unique_expansions = [e for e in _merge_unique([], expansions) if e]
    if unique_expansions:
        clean = f"{original} {' '.join(unique_expansions)}"
    meta["expansions"] = unique_expansions
    meta["detected_filters"] = detected.model_dump()
    return clean, detected, meta
