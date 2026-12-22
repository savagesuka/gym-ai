"""Планировщик недели: детерминированный каркас + LLM-выбор + fallback (A-3, A-6)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from ..data_access import load_exercises
from ..schemas import (
    PlanExercise,
    SearchFilters,
    UserProfile,
    Variant,
    WeekPlan,
    WorkoutDay,
)

_PROMPTS_DIR = Path(__file__).with_name("prompts")
_FALLBACK_SYSTEM_PROMPT = (
    "Ты — методист-тренер gym-ai. Верни только JSON WeekPlan из предложенных упражнений."
)


class RetrievalProtocol(Protocol):
    def find_exercises(self, query: str, filters: Any = None, k: int = 5) -> list[Any]: ...

    def find_knowledge(self, query: str, filters: Any = None, k: int = 5) -> list[Any]: ...


@dataclass(frozen=True)
class Slot:
    key: str
    query: str
    muscles: tuple[str, ...]
    compound: bool = True


@dataclass(frozen=True)
class DayTemplate:
    label: str
    slots: tuple[Slot, ...]


SLOTS: dict[str, Slot] = {
    "squat": Slot("squat", "приседания со штангой квадрицепсы ягодицы", ("quads", "glutes")),
    "lunge": Slot("lunge", "выпады на ноги ягодицы квадрицепсы", ("quads", "glutes")),
    "hinge": Slot("hinge", "румынская тяга становая бицепс бедра ягодицы", ("hamstrings", "glutes")),
    "horizontal_push": Slot("horizontal_push", "жим лёжа на грудь", ("chest",)),
    "vertical_push": Slot("vertical_push", "жим над головой плечи дельты", ("shoulders_front", "shoulders_side")),
    "horizontal_pull": Slot("horizontal_pull", "тяга к поясу на спину гантели", ("back_lats", "back_upper")),
    "vertical_pull": Slot("vertical_pull", "подтягивания тяга верхнего блока широчайшие", ("back_lats",)),
    "quads_iso": Slot("quads_iso", "разгибания ног на квадрицепс", ("quads",), compound=False),
    "ham_iso": Slot("ham_iso", "сгибания ног на бицепс бедра", ("hamstrings",), compound=False),
    "glutes": Slot("glutes", "ягодичный мост hip thrust ягодицы", ("glutes",)),
    "calves": Slot("calves", "подъёмы на носки икры", ("calves",), compound=False),
    "chest_iso": Slot("chest_iso", "сведения груди бабочка", ("chest",), compound=False),
    "biceps": Slot("biceps", "сгибания на бицепс", ("biceps",), compound=False),
    "triceps": Slot("triceps", "разгибания на трицепс", ("triceps",), compound=False),
    "shoulders_side": Slot(
        "shoulders_side", "махи гантелями в стороны средняя дельта", ("shoulders_side",), compound=False
    ),
    "shoulders_rear": Slot(
        "shoulders_rear", "задняя дельта разведения face pull", ("shoulders_rear",), compound=False
    ),
    "core": Slot("core", "планка упражнения на пресс", ("abs",), compound=False),
}

FULL_BODY_A = DayTemplate(
    "Full Body A", (SLOTS["squat"], SLOTS["horizontal_push"], SLOTS["horizontal_pull"], SLOTS["hinge"], SLOTS["core"])
)
FULL_BODY_B = DayTemplate(
    "Full Body B", (SLOTS["lunge"], SLOTS["vertical_push"], SLOTS["vertical_pull"], SLOTS["glutes"], SLOTS["core"])
)
FULL_BODY_C = DayTemplate(
    "Full Body C",
    (
        SLOTS["squat"],
        SLOTS["horizontal_push"],
        SLOTS["horizontal_pull"],
        SLOTS["biceps"],
        SLOTS["triceps"],
        SLOTS["calves"],
    ),
)
UPPER_A = DayTemplate(
    "Upper A",
    (
        SLOTS["horizontal_push"],
        SLOTS["vertical_pull"],
        SLOTS["vertical_push"],
        SLOTS["horizontal_pull"],
        SLOTS["shoulders_side"],
        SLOTS["biceps"],
        SLOTS["triceps"],
    ),
)
UPPER_B = DayTemplate(
    "Upper B",
    (
        SLOTS["horizontal_push"],
        SLOTS["vertical_pull"],
        SLOTS["vertical_push"],
        SLOTS["horizontal_pull"],
        SLOTS["shoulders_rear"],
        SLOTS["biceps"],
        SLOTS["triceps"],
    ),
)
LOWER_A = DayTemplate(
    "Lower A", (SLOTS["squat"], SLOTS["hinge"], SLOTS["lunge"], SLOTS["quads_iso"], SLOTS["calves"], SLOTS["core"])
)
LOWER_B = DayTemplate(
    "Lower B", (SLOTS["squat"], SLOTS["hinge"], SLOTS["lunge"], SLOTS["ham_iso"], SLOTS["glutes"], SLOTS["calves"])
)
PUSH_DAY = DayTemplate(
    "Push",
    (
        SLOTS["horizontal_push"],
        SLOTS["vertical_push"],
        SLOTS["shoulders_side"],
        SLOTS["chest_iso"],
        SLOTS["triceps"],
        SLOTS["triceps"],
    ),
)
PULL_DAY = DayTemplate(
    "Pull",
    (
        SLOTS["vertical_pull"],
        SLOTS["horizontal_pull"],
        SLOTS["shoulders_rear"],
        SLOTS["biceps"],
        SLOTS["biceps"],
    ),
)
LEGS_DAY = DayTemplate(
    "Legs",
    (
        SLOTS["squat"],
        SLOTS["hinge"],
        SLOTS["lunge"],
        SLOTS["quads_iso"],
        SLOTS["ham_iso"],
        SLOTS["calves"],
        SLOTS["core"],
    ),
)

_GOAL_RU = {"cut": "похудение", "maintain": "поддержание веса", "bulk": "набор массы"}
_GOAL_KB_QUERY = {
    "cut": "похудение дефицит калорий",
    "maintain": "поддержание веса калории",
    "bulk": "набор мышечной массы профицит",
}
_VARIANT_DESC = {
    "conservative": "меньше объёма и выше запас повторов",
    "balanced": "сбалансированный объём и интенсивность",
    "intense": "больше объёма и меньше запас повторов",
}
_UPPER = {
    "chest",
    "back_lats",
    "back_upper",
    "shoulders_front",
    "shoulders_side",
    "shoulders_rear",
    "biceps",
    "triceps",
    "forearms",
}
_DIFF_MAX = {"beginner": "beginner", "intermediate": "intermediate", "advanced": "advanced"}


def injury_load_tags(injuries: list[str] | tuple[str, ...] | str) -> set[str]:
    """Текстовые травмы профиля → запрещённые теги нагрузки."""
    text = " ".join(injuries).lower() if not isinstance(injuries, str) else injuries.lower()
    tags: set[str] = set()
    if "колен" in text:
        tags.add("knee_load")
    if "поясниц" in text or "низ спин" in text:
        tags.add("lower_back_load")
    if "плеч" in text:
        tags.add("shoulder_overhead")
    if "запяст" in text or "кист" in text:
        tags.add("wrist_load")
    return tags


def choose_split(days: int, experience: str) -> tuple[str, str, list[DayTemplate]]:
    """Возвращает (split_name, человекочитаемое название, шаблоны дней)."""
    days = max(2, min(6, int(days)))
    if days == 2:
        return "full_body_2_days", "Full Body 2 дня", [FULL_BODY_A, FULL_BODY_B]
    if days == 3:
        if experience == "beginner":
            return "full_body_3_days", "Full Body 3 дня", [FULL_BODY_A, FULL_BODY_B, FULL_BODY_C]
        return (
            "upper_lower_full_3_days",
            "Upper / Lower / Full 3 дня",
            [UPPER_A, LOWER_A, FULL_BODY_C],
        )
    if days == 4:
        return "upper_lower_4_days", "Upper / Lower 4 дня", [UPPER_A, LOWER_A, UPPER_B, LOWER_B]
    if days == 5:
        return (
            "upper_lower_ppl_5_days",
            "Upper / Lower / Push / Pull / Legs 5 дней",
            [UPPER_A, LOWER_A, PUSH_DAY, PULL_DAY, LEGS_DAY],
        )
    return (
        "ppl_5_6_days",
        "Push / Pull / Legs 6 дней",
        [PUSH_DAY, PULL_DAY, LEGS_DAY, PUSH_DAY, PULL_DAY, LEGS_DAY],
    )


@dataclass(frozen=True)
class _Volume:
    rir: int
    compound_sets: int
    isolation_sets: int
    compound_reps: tuple[int, int]
    isolation_reps: tuple[int, int]


def _volume(profile: UserProfile, variant: Variant) -> _Volume:
    base_sets = 4 if profile.experience == "advanced" else 3
    rir = {"beginner": 3, "intermediate": 2, "advanced": 2}[profile.experience]
    mult = 1.0
    if variant == "conservative":
        mult, rir = 0.8, rir + 1
    elif variant == "intense":
        mult, rir = 1.15, max(1, rir - 1)
    compound_sets = max(2, min(5, int(round(base_sets * mult))))
    isolation_sets = max(2, min(5, int(round(3 * mult))))
    compound_reps = {"cut": (10, 12), "maintain": (8, 12), "bulk": (6, 10)}[profile.goal]
    isolation_reps = {"cut": (12, 15), "maintain": (10, 12), "bulk": (8, 12)}[profile.goal]
    return _Volume(
        rir=max(1, min(4, rir)),
        compound_sets=compound_sets,
        isolation_sets=isolation_sets,
        compound_reps=compound_reps,
        isolation_reps=isolation_reps,
    )


def _first_sentence(text: str, limit: int = 160) -> str:
    cleaned = " ".join(str(text or "").split())
    if not cleaned:
        return ""
    for sep in (". ", "! ", "? "):
        if sep in cleaned:
            cleaned = cleaned.split(sep, 1)[0] + "."
            break
    return cleaned[:limit]


def _load_catalog() -> dict[str, dict[str, Any]]:
    return {e["id"]: e for e in load_exercises()}


def _equipment_ok(ex: dict[str, Any], profile: UserProfile) -> bool:
    allowed = set(profile.equipment) | {"bodyweight"}
    return set(ex.get("equipment") or []) <= allowed


def _filters_for(profile: UserProfile, slot: Slot | None, forbidden_tags: set[str]) -> SearchFilters:
    return SearchFilters(
        include_muscles=list(slot.muscles) if slot else [],
        include_equipment=list(profile.equipment),
        exclude_load_tags=sorted(forbidden_tags),
        difficulty_max=_DIFF_MAX[profile.experience],
        home_context=profile.training_place == "home",
    )


def _make_plan_exercise(
    slot: Slot,
    exercise: dict[str, Any],
    params: _Volume,
) -> PlanExercise:
    sets = params.compound_sets if slot.compound else params.isolation_sets
    rep_min, rep_max = params.compound_reps if slot.compound else params.isolation_reps
    if slot.key in ("squat", "hinge"):
        rest = 150
    elif slot.compound:
        rest = 120
    else:
        rest = 60
    tech = exercise.get("technique") or []
    is_bodyweight = set(exercise.get("equipment") or []) <= {"bodyweight"}
    note = (
        "Собственный вес"
        if is_bodyweight
        else "Подберите вес так, чтобы в запасе оставалось 3–4 повтора (RIR 3–4)"
    )
    return PlanExercise(
        exercise_id=exercise["id"],
        name_ru=exercise.get("name_ru", ""),
        sets=sets,
        rep_min=rep_min,
        rep_max=rep_max,
        rest_sec=rest,
        target_weight_kg=None,
        rir=params.rir,
        target_reps=None,
        note=note,
        technique_short=_first_sentence(tech[0] if tech else ""),
    )


def _pick_candidate(
    docs: list[Any],
    offset: int,
    used_ids: set[str],
    catalog: dict[str, dict[str, Any]],
    profile: UserProfile,
    forbidden_tags: set[str],
) -> tuple[dict[str, Any] | None, str]:
    if not docs:
        return None, ""
    for step in range(len(docs)):
        doc = docs[(offset + step) % len(docs)]
        meta = getattr(doc, "metadata", {}) or {}
        eid = str(meta.get("exercise_id") or getattr(doc, "id", ""))
        if not eid or eid in used_ids:
            continue
        ex = catalog.get(eid)
        if ex is None:
            continue
        if forbidden_tags & set(ex.get("contraindications") or []):
            continue
        if not _equipment_ok(ex, profile):
            continue
        return ex, eid
    return None, ""


def _fill_day(
    exercises: list[PlanExercise],
    used_ids: set[str],
    profile: UserProfile,
    forbidden_tags: set[str],
    params: _Volume,
    retrieval: RetrievalProtocol,
    catalog: dict[str, dict[str, Any]],
) -> None:
    if len(exercises) >= 4:
        return
    filler_slot = Slot("filler", "базовые упражнения всё тело", ())
    for attempt in range(2):
        filters = _filters_for(profile, None, forbidden_tags)
        if attempt == 1:
            filters.difficulty_max = None
        docs = retrieval.find_exercises(
            "базовые упражнения всё тело", filters=filters.model_dump(), k=20
        ) or []
        for doc in docs:
            meta = getattr(doc, "metadata", {}) or {}
            eid = str(meta.get("exercise_id") or getattr(doc, "id", ""))
            if not eid or eid in used_ids:
                continue
            ex = catalog.get(eid)
            if ex is None or forbidden_tags & set(ex.get("contraindications") or []):
                continue
            if not _equipment_ok(ex, profile):
                continue
            exercises.append(_make_plan_exercise(filler_slot, ex, params))
            used_ids.add(eid)
            if len(exercises) >= 4:
                return


def _kb_citations(retrieval: RetrievalProtocol, profile: UserProfile, split_name: str) -> list[str]:
    queries = [
        {
            "full_body_2_days": "full-body тренировки 2 3 раза в неделю",
            "full_body_3_days": "full-body тренировки 2 3 раза в неделю",
            "upper_lower_full_3_days": "full-body upper lower тренировки в неделю",
            "upper_lower_4_days": "upper lower 4 тренировки в неделю",
            "upper_lower_ppl_5_days": "upper lower push pull legs 5 тренировок",
            "ppl_5_6_days": "push pull legs 5 6 тренировок",
        }.get(split_name, "прогрессивная перегрузка"),
        _GOAL_KB_QUERY[profile.goal],
        "прогрессивная перегрузка",
    ]
    if profile.experience == "beginner":
        queries.append("первый месяц в зале новичку")
    if profile.training_place == "home":
        queries.append("домашняя тренировка гантелями резинками")
    ids: list[str] = []
    for query in queries:
        for doc in retrieval.find_knowledge(query, k=2) or []:
            doc_id = str((getattr(doc, "metadata", {}) or {}).get("doc_id") or getattr(doc, "id", ""))
            if doc_id and doc_id not in ids:
                ids.append(doc_id)
    return ids


def _kb_snippets(retrieval: RetrievalProtocol, queries: list[str]) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    for query in queries:
        for doc in retrieval.find_knowledge(query, k=1) or []:
            meta = getattr(doc, "metadata", {}) or {}
            doc_id = str(meta.get("doc_id") or getattr(doc, "id", ""))
            if not doc_id or doc_id in seen:
                continue
            seen.add(doc_id)
            text = " ".join(str(getattr(doc, "text", "")).split())[:280]
            lines.append(f"- [{doc_id}] {getattr(doc, 'title', '')}: {text}")
    return lines


def _render_template(name: str, values: dict[str, str]) -> str:
    text = (_PROMPTS_DIR / name).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def _system_prompt() -> str:
    path = _PROMPTS_DIR / "planner_system.md"
    return path.read_text(encoding="utf-8") if path.exists() else _FALLBACK_SYSTEM_PROMPT


def _profile_summary(profile: UserProfile) -> str:
    equipment = ", ".join(profile.equipment) or "нет"
    injuries = "; ".join(profile.injuries) or "нет"
    notes = "; ".join(profile.medical_notes) or "нет"
    return (
        f"- Цель: {_GOAL_RU[profile.goal]} ({profile.goal}); пол: {profile.sex}; возраст: {profile.age}; "
        f"рост: {profile.height_cm} см; вес: {profile.weight_kg} кг.\n"
        f"- Опыт: {profile.experience}; тренировок в неделю: {profile.days_per_week}; "
        f"место: {profile.training_place}; оборудование: {equipment}.\n"
        f"- Травмы/ограничения: {injuries}; медицинские заметки: {notes}; "
        f"сон: {profile.sleep_hours} ч; шаги: {profile.steps_per_day}; активность: {profile.activity_level}."
    )


def _rules_summary(profile: UserProfile, split_title: str, params: _Volume, variant: Variant) -> str:
    return (
        f"- Сплит: {split_title}; вариант: {variant} ({_VARIANT_DESC[variant]}).\n"
        f"- Подходов: базовые {params.compound_sets}, изоляция {params.isolation_sets} (2–5).\n"
        f"- Повторы: базовые {params.compound_reps[0]}–{params.compound_reps[1]}, "
        f"изоляция {params.isolation_reps[0]}–{params.isolation_reps[1]}.\n"
        f"- RIR: {params.rir} (первая неделя — подбор веса, target_weight_kg = null).\n"
        "- Отдых: приседания/тяга 150 с, базовые 120 с, изоляция 60 с.\n"
        "- Нет упражнений с запрещёнными тегами нагрузки; оборудование — только из профиля "
        "(собственный вес доступен всегда); один exercise_id не повторяется внутри дня."
    )


def _build_draft(
    profile: UserProfile,
    split_name: str,
    split_title: str,
    templates: list[DayTemplate],
    variant: Variant,
    retrieval: RetrievalProtocol,
    catalog: dict[str, dict[str, Any]],
    forbidden_tags: set[str],
    citations: list[str],
    created_at: str,
) -> tuple[WeekPlan, set[str], str]:
    params = _volume(profile, variant)
    slot_docs: dict[str, list[Any]] = {}
    slot_occ: dict[str, int] = {}
    days: list[WorkoutDay] = []
    allowed_union: set[str] = set()
    candidates_text: list[str] = ["Кандидаты (exercise_id) по дням и слотам:"]

    for day_idx, template in enumerate(templates, start=1):
        used_ids: set[str] = set()
        exercises: list[PlanExercise] = []
        candidates_text.append(f"День {day_idx} · {template.label}:")
        for slot in template.slots:
            if slot.key not in slot_docs:
                filters = _filters_for(profile, slot, forbidden_tags)
                slot_docs[slot.key] = list(
                    retrieval.find_exercises(slot.query, filters=filters.model_dump(), k=8) or []
                )
            docs = slot_docs[slot.key]
            option_ids: list[str] = []
            for doc in docs[:4]:
                meta = getattr(doc, "metadata", {}) or {}
                eid = str(meta.get("exercise_id") or getattr(doc, "id", ""))
                if eid and eid not in option_ids:
                    option_ids.append(eid)
            if option_ids:
                candidates_text.append(f"  {slot.key}: {', '.join(option_ids)}")
            offset = slot_occ.get(slot.key, 0)
            slot_occ[slot.key] = offset + 1
            ex, eid = _pick_candidate(docs, offset, used_ids, catalog, profile, forbidden_tags)
            if ex is None or not eid:
                continue
            used_ids.add(eid)
            allowed_union.add(eid)
            exercises.append(_make_plan_exercise(slot, ex, params))

        _fill_day(exercises, used_ids, profile, forbidden_tags, params, retrieval, catalog)
        allowed_union.update(pe.exercise_id for pe in exercises)
        exercises = exercises[:8]
        focus: list[str] = []
        for slot in template.slots:
            for muscle in slot.muscles:
                if muscle not in focus:
                    focus.append(muscle)
        total_sets = sum(pe.sets for pe in exercises)
        estimated = max(20, min(90, int(round(8 + len(exercises) * 6 + total_sets * 1.2))))
        days.append(
            WorkoutDay(
                day_index=day_idx,
                title=f"День {day_idx} · {template.label}",
                focus_muscles=focus,
                exercises=exercises,
                estimated_minutes=estimated,
            )
        )

    summary = (
        f"{split_title}: {len(days)} тренировок в неделю, вариант «{variant}», "
        f"RIR {params.rir}, базовые упражнения {params.compound_sets}×{params.compound_reps[0]}–{params.compound_reps[1]}."
    )
    if profile.experience == "beginner" and profile.days_per_week > 3:
        summary += (
            f" Для новичка рекомендуем 2–3 тренировки в неделю; план составлен на {len(days)} дней "
            "с пометкой — следите за восстановлением."
        )
    rationale = (
        f"Сплит «{split_title}» выбран под {profile.days_per_week} тренировок в неделю и уровень "
        f"{profile.experience}. Цель — {_GOAL_RU[profile.goal]}: {_VARIANT_DESC[variant]}. "
        f"Рабочий диапазон повторов и RIR {params.rir}; первая неделя — подбор веса. "
        "Упражнения подобраны поиском по каталогу с учётом оборудования и ограничений."
    )
    if profile.training_place == "home":
        rationale += " Тренировка домашняя: используются только доступные снаряды и собственный вес."

    draft = WeekPlan(
        plan_id=f"{profile.user_id}-{variant}-{uuid4().hex[:6]}",
        user_id=profile.user_id,
        variant=variant,
        created_at=created_at,
        goal=profile.goal,
        split_name=split_name,
        days_per_week=len(days),
        days=days,
        summary=summary,
        rationale=rationale,
        citations=list(dict.fromkeys(citations)),
    )
    return draft, allowed_union, "\n".join(candidates_text)


def validate_generated_plan(
    plan: WeekPlan,
    *,
    profile: UserProfile,
    templates: list[DayTemplate],
    allowed_ids: set[str],
    catalog: dict[str, dict[str, Any]],
    forbidden_tags: set[str],
    kb_ids: set[str] | None = None,
) -> list[str]:
    """Детерминированные проверки плана после LLM (A-3/A-6)."""
    errors: list[str] = []
    allowed_eq = set(profile.equipment) | {"bodyweight"}
    if len(plan.days) != len(templates):
        errors.append(f"дней {len(plan.days)}, ожидалось {len(templates)}")
    day_indices = [d.day_index for d in plan.days]
    if sorted(day_indices) != list(range(1, len(templates) + 1)):
        errors.append(f"day_index должны быть 1..{len(templates)}: {day_indices}")
    for day in plan.days:
        if not (4 <= len(day.exercises) <= 8):
            errors.append(f"день {day.day_index}: упражнений {len(day.exercises)}, нужно 4–8")
        seen: set[str] = set()
        for pe in day.exercises:
            if pe.exercise_id in seen:
                errors.append(f"день {day.day_index}: дубль {pe.exercise_id}")
            seen.add(pe.exercise_id)
            if pe.exercise_id not in catalog:
                errors.append(f"день {day.day_index}: неизвестное упражнение {pe.exercise_id}")
                continue
            if allowed_ids and pe.exercise_id not in allowed_ids:
                errors.append(f"день {day.day_index}: {pe.exercise_id} не из кандидатов")
            ex = catalog[pe.exercise_id]
            if forbidden_tags & set(ex.get("contraindications") or []):
                errors.append(f"день {day.day_index}: {pe.exercise_id} запрещён по травмам")
            if not set(ex.get("equipment") or []) <= allowed_eq:
                errors.append(f"день {day.day_index}: {pe.exercise_id} требует недоступное оборудование")
            if pe.name_ru and pe.name_ru != ex.get("name_ru"):
                errors.append(f"день {day.day_index}: name_ru не совпадает с каталогом у {pe.exercise_id}")
            if pe.target_weight_kg is not None:
                errors.append(f"день {day.day_index}: {pe.exercise_id} target_weight_kg должен быть null на первой неделе")
            if not (2 <= pe.sets <= 5):
                errors.append(f"день {day.day_index}: {pe.exercise_id} sets={pe.sets} вне 2–5")
            if not (5 <= pe.rep_min <= pe.rep_max <= 20):
                errors.append(f"день {day.day_index}: {pe.exercise_id} диапазон повторов некорректен")
            if not (30 <= pe.rest_sec <= 300):
                errors.append(f"день {day.day_index}: {pe.exercise_id} rest_sec={pe.rest_sec} вне 30–300")
            if pe.rir is not None and not (1 <= pe.rir <= 4):
                errors.append(f"день {day.day_index}: {pe.exercise_id} rir={pe.rir} вне 1–4")
        if not day.title:
            errors.append(f"день {day.day_index}: пустой title")
        if not (10 <= day.estimated_minutes <= 240):
            errors.append(f"день {day.day_index}: estimated_minutes вне 10–240")
    if kb_ids is not None:
        bad = [c for c in plan.citations if c not in kb_ids]
        if bad:
            errors.append(f"неизвестные citations: {bad}")
    return errors


def _finalize_llm_plan(
    candidate: WeekPlan,
    draft: WeekPlan,
    catalog: dict[str, dict[str, Any]],
) -> WeekPlan:
    candidate.plan_id = draft.plan_id
    candidate.user_id = draft.user_id
    candidate.variant = draft.variant
    candidate.created_at = draft.created_at
    candidate.goal = draft.goal
    candidate.split_name = draft.split_name
    candidate.days_per_week = draft.days_per_week
    candidate.summary = candidate.summary or draft.summary
    candidate.rationale = candidate.rationale or draft.rationale
    candidate.citations = candidate.citations or draft.citations
    for day in candidate.days:
        for pe in day.exercises:
            ex = catalog.get(pe.exercise_id) or {}
            if not pe.name_ru:
                pe.name_ru = str(ex.get("name_ru", ""))
            if not pe.technique_short:
                tech = ex.get("technique") or []
                pe.technique_short = _first_sentence(tech[0] if tech else "")
            if not pe.note:
                pe.note = (
                    "Собственный вес"
                    if set(ex.get("equipment") or []) <= {"bodyweight"}
                    else "Подберите вес так, чтобы в запасе оставалось 3–4 повтора (RIR 3–4)"
                )
    return candidate


def generate_plan_options(
    profile: UserProfile,
    retrieval: RetrievalProtocol,
    llm: Any = None,
    *,
    now: str | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> list[WeekPlan]:
    """3 варианта недельного плана: conservative / balanced / intense (A-3)."""
    diag = diagnostics if diagnostics is not None else {}
    for key in ("llm_calls", "llm_valid", "repairs", "fallbacks"):
        diag.setdefault(key, 0)

    catalog = _load_catalog()
    forbidden_tags = injury_load_tags(profile.injuries)
    split_name, split_title, templates = choose_split(profile.days_per_week, profile.experience)
    citations = _kb_citations(retrieval, profile, split_name)
    created_at = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    kb_ids = set(citations)
    system_prompt = _system_prompt()

    variants: list[Variant] = ["conservative", "balanced", "intense"]
    plans: list[WeekPlan] = []
    for variant in variants:
        draft, allowed_ids, candidates_text = _build_draft(
            profile=profile,
            split_name=split_name,
            split_title=split_title,
            templates=templates,
            variant=variant,
            retrieval=retrieval,
            catalog=catalog,
            forbidden_tags=forbidden_tags,
            citations=citations,
            created_at=created_at,
        )
        if llm is None:
            plans.append(draft)
            continue

        params = _volume(profile, variant)
        kb_queries = [split_title] + [_GOAL_KB_QUERY[profile.goal]]
        kb_lines = _kb_snippets(retrieval, kb_queries)
        prompt = _render_template(
            "planner_user.md",
            {
                "PROFILE": _profile_summary(profile),
                "RULES": _rules_summary(profile, split_title, params, variant),
                "KB": "\n".join(kb_lines) or "- (сниппеты недоступны)",
                "CANDIDATES": candidates_text,
                "DRAFT_JSON": json.dumps(draft.model_dump(), ensure_ascii=False, indent=2),
            },
        )
        chosen: WeekPlan | None = None
        for attempt in range(2):
            diag["llm_calls"] += 1
            try:
                raw = llm.generate_structured(prompt, WeekPlan, system=system_prompt)
            except Exception:
                break
            if not isinstance(raw, WeekPlan):
                try:
                    raw = WeekPlan.model_validate(raw)
                except Exception:
                    errors = ["ответ не соответствует WeekPlan"]
                else:
                    errors = []
            else:
                errors = []
            if not errors:
                errors = validate_generated_plan(
                    raw,
                    profile=profile,
                    templates=templates,
                    allowed_ids=allowed_ids,
                    catalog=catalog,
                    forbidden_tags=forbidden_tags,
                    kb_ids=kb_ids,
                )
            if not errors:
                chosen = _finalize_llm_plan(raw, draft, catalog)
                diag["llm_valid"] += 1
                break
            if attempt == 0:
                diag["repairs"] += 1
                prompt += (
                    "\n\nИсправь ошибки валидации и верни снова только JSON WeekPlan:\n"
                    + "\n".join(f"- {e}" for e in errors[:10])
                )
        if chosen is None:
            diag["fallbacks"] += 1
            plans.append(draft)
        else:
            plans.append(chosen)
    return plans
