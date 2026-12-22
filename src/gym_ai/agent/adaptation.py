"""Движок адаптации тренировочного плана (A-4, A-5).

Правила — детерминированные, в коде; LLM для объяснений не обязателен.
См. docs/agent_rules.md — там зафиксированы приоритеты и шаблоны причин.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ..data_access import load_exercises, load_kb_ids
from ..schemas import (
    AdaptationResult,
    Change,
    ExerciseLog,
    ExerciseState,
    PlanExercise,
    PlanState,
    SearchFilters,
    SetLog,
    UserProfile,
    WeekPlan,
    WorkoutDay,
    WorkoutLog,
)
from .planner import injury_load_tags

UPPER_MUSCLES = {
    "chest",
    "back_lats",
    "back_upper",
    "lower_back",
    "shoulders_front",
    "shoulders_side",
    "shoulders_rear",
    "biceps",
    "triceps",
    "forearms",
}
LOWER_MUSCLES = {"quads", "hamstrings", "glutes", "calves"}
STATIC_KB = {
    "progressive_overload",
    "double_progression",
    "rir_rpe",
    "deload",
    "plateau",
    "pain_red_flags",
    "knee_safety",
    "lower_back_safety",
    "shoulder_safety",
    "sleep",
    "stress_and_recovery",
    "missed_workouts_and_illness",
}
_LOCATION_TAGS = (
    ("колен", "knee_load"),
    ("поясниц", "lower_back_load"),
    ("спин", "lower_back_load"),
    ("плеч", "shoulder_overhead"),
    ("запяст", "wrist_load"),
    ("кист", "wrist_load"),
)
_LOCATION_REASON = (
    ("колен", "knee_pain"),
    ("поясниц", "lower_back_pain"),
    ("плеч", "shoulder_pain"),
    ("запяст", "wrist_pain"),
)
_LOCATION_DOC = (
    ("колен", "knee_safety"),
    ("поясниц", "lower_back_safety"),
    ("плеч", "shoulder_safety"),
)
_DEFAULT_RPE = 8.0


@dataclass
class _EntryStats:
    entry: ExerciseLog
    done: list[SetLog] = field(default_factory=list)
    sets_done: int = 0
    all_sets_done: bool = False
    hit_top: bool = False
    below_min: bool = False
    avg_rpe: float = _DEFAULT_RPE
    min_reps: int | None = None
    max_e1rm: float | None = None
    actual_weight: float | None = None


def e1rm(weight_kg: float, reps: int) -> float:
    """Epley: вес × (1 + повторы / 30), округление до 0.1."""
    return round(weight_kg * (1.0 + reps / 30.0), 1)


def _fmt(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _catalog() -> dict[str, dict[str, Any]]:
    return {e["id"]: e for e in load_exercises()}


def _kb_citations(candidates: list[str]) -> list[str]:
    available = set(load_kb_ids()) | STATIC_KB
    result: list[str] = []
    for doc_id in candidates:
        if doc_id in available and doc_id not in result:
            result.append(doc_id)
    return result


def _analyze(entry: ExerciseLog) -> _EntryStats:
    done = [s for s in entry.sets if s.done]
    stats = _EntryStats(entry=entry, done=done, sets_done=len(done))
    stats.all_sets_done = entry.target_sets > 0 and stats.sets_done >= entry.target_sets
    if done:
        reps = [int(s.reps) for s in done]
        stats.hit_top = all(r >= entry.target_rep_max for r in reps)
        stats.below_min = any(r < entry.target_rep_min for r in reps)
        stats.min_reps = min(reps)
        rpes = [float(s.rpe) for s in done if s.rpe is not None]
        stats.avg_rpe = sum(rpes) / len(rpes) if rpes else _DEFAULT_RPE
        weighted = [(float(s.weight_kg), int(s.reps)) for s in done if s.weight_kg is not None]
        if weighted:
            stats.actual_weight = max(w for w, _ in weighted)
            stats.max_e1rm = max(e1rm(w, r) for w, r in weighted if r > 0) if any(r > 0 for _, r in weighted) else None
    return stats


def _location_tags(location: str | None) -> set[str]:
    loc = (location or "").lower()
    tags: set[str] = set()
    for key, tag in _LOCATION_TAGS:
        if key in loc:
            tags.add(tag)
    return tags


def _reason_for_location(location: str | None) -> str:
    loc = (location or "").lower()
    for key, reason in _LOCATION_REASON:
        if key in loc:
            return reason
    return "pain"


def _doc_for_location(location: str | None) -> list[str]:
    loc = (location or "").lower()
    docs = [doc for key, doc in _LOCATION_DOC if key in loc]
    docs.append("pain_red_flags")
    return docs


def _is_lower(exercise: dict[str, Any] | None) -> bool:
    if not exercise:
        return False
    primary = set(exercise.get("primary_muscles") or [])
    return bool(primary) and primary <= LOWER_MUSCLES


def _zone_label(exercise: dict[str, Any] | None) -> str:
    if exercise and "dumbbell" in set(exercise.get("equipment") or []):
        return "гантели, шаг 2 кг"
    if _is_lower(exercise):
        return "низ тела"
    return "верх тела"


def _increase_weight_value(weight: float, exercise: dict[str, Any] | None) -> float:
    if exercise and "dumbbell" in set(exercise.get("equipment") or []):
        step = 2.0
    elif _is_lower(exercise):
        step = 5.0
    else:
        step = 2.5
    raw = min(weight + step, weight * 1.10)
    capped = int(raw * 2) / 2.0
    if capped <= weight:
        capped = int((weight + 0.5) * 2) / 2.0
    if capped > weight * 1.10 + 1e-9:
        capped = round(weight * 1.10, 1)
    return round(capped, 1)


def _decrease_weight_value(weight: float) -> float:
    return round(weight * 0.9, 1)


def _replacement_exercise(pe: PlanExercise, new_id: str, ex: dict[str, Any]) -> PlanExercise:
    tech = ex.get("technique") or []
    short = " ".join(str(tech[0]).split())[:160] if tech else pe.technique_short
    return PlanExercise(
        exercise_id=new_id,
        name_ru=str(ex.get("name_ru") or pe.name_ru),
        sets=pe.sets,
        rep_min=pe.rep_min,
        rep_max=pe.rep_max,
        rest_sec=pe.rest_sec,
        target_weight_kg=None,
        rir=pe.rir,
        target_reps=None,
        note="Замена по ограничениям — подберите вес по RIR 3–4",
        technique_short=short,
    )


def _apply_change_to_exercise(pe: PlanExercise, change: Change, catalog: dict[str, dict[str, Any]]) -> None:
    if change.change_type in {"increase_weight", "decrease_weight", "deload"}:
        pe.target_weight_kg = float(change.new_value) if change.new_value is not None else None
    elif change.change_type == "increase_reps":
        if change.field == "target_reps":
            pe.target_reps = int(change.new_value) if change.new_value is not None else None
        elif change.field == "rep_range" and isinstance(change.new_value, str) and "-" in change.new_value:
            lo, hi = change.new_value.split("-", 1)
            pe.rep_min, pe.rep_max = int(lo), int(hi)
    elif change.change_type == "change_sets":
        pe.sets = int(change.new_value)
    elif change.change_type == "rotate_reps":
        if isinstance(change.new_value, str) and "-" in change.new_value:
            lo, hi = change.new_value.split("-", 1)
            pe.rep_min, pe.rep_max = int(lo), int(hi)
        pe.target_reps = None
    elif change.change_type == "replace" and change.new_value:
        new_id = str(change.new_value)
        ex = catalog.get(new_id, {"name_ru": change.exercise_name})
        replacement = _replacement_exercise(pe, new_id, ex)
        for attr in ("exercise_id", "name_ru", "sets", "rep_min", "rep_max", "rest_sec",
                     "target_weight_kg", "rir", "target_reps", "note", "technique_short"):
            setattr(pe, attr, getattr(replacement, attr))


def apply_changes_to_day(
    day: WorkoutDay,
    changes: list[Change],
    catalog: dict[str, dict[str, Any]] | None = None,
) -> WorkoutDay:
    """Возвращает копию дня с применёнными изменениями (по exercise_id)."""
    cat = catalog if catalog is not None else _catalog()
    new_day = day.model_copy(deep=True)
    for pe in new_day.exercises:
        for change in changes:
            if change.exercise_id == pe.exercise_id:
                _apply_change_to_exercise(pe, change, cat)
    return new_day


def apply_changes_to_plan(plan: WeekPlan, changes: list[Change], catalog: dict[str, dict[str, Any]] | None = None) -> WeekPlan:
    """Применяет изменения ко всем дням плана (для сохранения прогрессии в будущих неделях)."""
    cat = catalog if catalog is not None else _catalog()
    new_plan = plan.model_copy(deep=True)
    new_plan.days = [apply_changes_to_day(day, changes, cat) for day in new_plan.days]
    return new_plan


def apply_return_protocol(plan: WeekPlan, days_gap: int = 0) -> tuple[WeekPlan, list[Change]]:
    """Протокол возврата после перерыва/болезни: −10% вес и −1 подход на первую неделю (A-5)."""
    new_plan = plan.model_copy(deep=True)
    changes: list[Change] = []
    gap_text = f" {days_gap} дн." if days_gap else ""
    for day in new_plan.days:
        for pe in day.exercises:
            reason = (
                f"Перерыв{gap_text}: возврат после перерыва — снижаем вес на 10% и убираем 1 подход. "
                "Первую неделю прогрессия не назначается."
            )
            if pe.target_weight_kg is not None and pe.target_weight_kg > 0:
                old_w = pe.target_weight_kg
                pe.target_weight_kg = _decrease_weight_value(old_w)
                changes.append(
                    Change(
                        exercise_id=pe.exercise_id,
                        exercise_name=pe.name_ru,
                        change_type="decrease_weight",
                        field="target_weight_kg",
                        old_value=old_w,
                        new_value=pe.target_weight_kg,
                        reason=reason,
                    )
                )
            if pe.sets > 1:
                old_sets = pe.sets
                pe.sets = old_sets - 1
                changes.append(
                    Change(
                        exercise_id=pe.exercise_id,
                        exercise_name=pe.name_ru,
                        change_type="change_sets",
                        field="sets",
                        old_value=old_sets,
                        new_value=pe.sets,
                        reason=reason,
                    )
                )
    return new_plan, changes


def shift_days_after_missed(plan: WeekPlan, missed_day_index: int) -> WeekPlan:
    """Перенос пропущенного дня в конец недели без изменения весов (A-5)."""
    new_plan = plan.model_copy(deep=True)
    days = sorted(new_plan.days, key=lambda d: d.day_index)
    missed = next((d for d in days if d.day_index == missed_day_index), None)
    if missed is None:
        return new_plan
    rest = [d for d in days if d.day_index != missed_day_index]
    reordered = rest + [missed]
    for idx, day in enumerate(reordered, start=1):
        day.day_index = idx
    new_plan.days = reordered
    return new_plan


def _find_replacement(
    exercise_id: str,
    retrieval: Any,
    profile: UserProfile,
    banned_tags: set[str],
    reason: str,
    extra_exclude: list[str] | None = None,
) -> tuple[str, str, str] | None:
    """Возвращает (new_id, new_name, why) или None."""
    if retrieval is None:
        return None
    excluded_ids = [exercise_id, *[x for x in (extra_exclude or []) if x != exercise_id]]
    constraints = SearchFilters(
        include_equipment=list(profile.equipment),
        exclude_load_tags=sorted(banned_tags),
        exclude_ids=excluded_ids,
        home_context=profile.training_place == "home",
    )
    try:
        docs = retrieval.substitute_exercise(
            exercise_id, reason, constraints=constraints.model_dump(), k=8
        ) or []
    except Exception:
        return None
    catalog = _catalog()
    reason_low = (reason or "").lower()
    knee_pain = "knee" in reason_low or "колен" in reason_low
    diff_rank = {"beginner": 0, "intermediate": 1, "advanced": 2}

    def collect(docs_in: list[Any], why_key: str = "why") -> list[tuple[tuple[int, int, float], str, str, str]]:
        items: list[tuple[tuple[int, int, float], str, str, str]] = []
        for doc in docs_in:
            meta = getattr(doc, "metadata", {}) or {}
            new_id = str(meta.get("exercise_id") or getattr(doc, "id", ""))
            if not new_id or new_id == exercise_id:
                continue
            ex = catalog.get(new_id) or meta
            if banned_tags & set(ex.get("contraindications") or []):
                continue
            prim = set(ex.get("primary_muscles") or [])
            if knee_pain and prim & {"quads"}:
                # при боли в колене не предлагаем квадрицепс-доминантные варианты
                continue
            safe = 0 if knee_pain and prim and prim <= {"glutes", "hamstrings"} else (1 if knee_pain else 0)
            rank = (safe, diff_rank.get(ex.get("difficulty"), 1), -float(getattr(doc, "score", 0.0)))
            new_name = str(getattr(doc, "title", "") or ex.get("name_ru") or new_id)
            items.append((rank, new_id, new_name, str(meta.get(why_key) or "")))
        return items

    candidates = collect(docs)
    if not candidates and retrieval is not None:
        # Fallback: ищем замену по безопасным мышечным группам через find_exercises
        safe_muscles_by_reason = {
            "knee": ["glutes", "hamstrings"],
            "lower_back": ["chest", "back_upper"],
            "shoulder": ["chest", "back_lats"],
            "wrist": ["chest", "back_lats"],
        }
        key = next((k for k in safe_muscles_by_reason if k in reason_low), None)
        muscles = safe_muscles_by_reason.get(key, [])
        query = (
            "упражнения на ягодицы и бицепс бедра без нагрузки на колени"
            if knee_pain
            else "безопасные упражнения без противопоказаний"
        )
        fb_filters = SearchFilters(
            include_muscles=muscles,
            include_equipment=list(profile.equipment),
            exclude_load_tags=sorted(banned_tags),
            exclude_ids=excluded_ids,
            home_context=profile.training_place == "home",
        )
        try:
            fb_docs = retrieval.find_exercises(query, filters=fb_filters.model_dump(), k=10) or []
        except Exception:
            fb_docs = []
        candidates = collect(fb_docs)
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    _rank, new_id, new_name, why = candidates[0]
    if not why:
        why = "подобрано по каталогу с учётом ограничений"
    return new_id, new_name, why


def _sanitize_next_day(
    day: WorkoutDay,
    banned_tags: set[str],
    catalog: dict[str, dict[str, Any]],
    retrieval: Any,
    profile: UserProfile,
    reason: str,
) -> WorkoutDay:
    """Убирает из следующего дня упражнения с запрещёнными тегами нагрузки."""
    new_exercises: list[PlanExercise] = []
    for pe in day.exercises:
        ex = catalog.get(pe.exercise_id)
        if ex is None or not (set(ex.get("contraindications") or []) & banned_tags):
            new_exercises.append(pe)
            continue
        found = _find_replacement(pe.exercise_id, retrieval, profile, banned_tags, reason)
        if found is None:
            continue
        new_id, _new_name, _why = found
        new_exercises.append(_replacement_exercise(pe, new_id, catalog.get(new_id, {})))
    day.exercises = new_exercises
    return day


def _replace_change(
    stat: _EntryStats,
    catalog: dict[str, dict[str, Any]],
    retrieval: Any,
    profile: UserProfile,
    banned_tags: set[str],
    reason: str,
    old_exercise_id: str | None = None,
) -> tuple[Change, str | None]:
    eid = stat.entry.exercise_id
    original = catalog.get(eid) or {}
    loc = stat.entry.pain_location or "не указана"
    found = _find_replacement(eid, retrieval, profile, banned_tags, reason)
    if found is None:
        return (
            Change(
                exercise_id=eid,
                exercise_name=str(original.get("name_ru") or eid),
                change_type="hold",
                field="target_weight_kg",
                old_value=stat.entry.target_weight_kg,
                new_value=stat.entry.target_weight_kg,
                reason=(
                    f"Боль в области «{loc}»: замену подобрать не удалось, повышение веса исключено. "
                    "Если боль сохраняется — обратитесь к врачу."
                ),
            ),
            None,
        )
    new_id, new_name, why = found
    reason_text = (
        f"Боль в области «{loc}»: упражнение заменено на «{new_name}»"
        + (f" ({why})" if why else "")
        + ", повышение веса исключено. Если боль сохраняется — обратитесь к врачу."
    )
    return (
        Change(
            exercise_id=eid,
            exercise_name=str(original.get("name_ru") or eid),
            change_type="replace",
            field="exercise_id",
            old_value=eid,
            new_value=new_id,
            reason=reason_text,
        ),
        new_id,
    )


def _update_entry_state(
    state: PlanState,
    prev_state: PlanState,
    stat: _EntryStats,
    *,
    count_failures: bool = True,
    update_stagnant: bool = True,
    reset_stagnant: bool = False,
) -> None:
    eid = stat.entry.exercise_id
    prev = prev_state.exercise_states.get(eid) or ExerciseState()
    cur = state.exercise_states.get(eid) or ExerciseState()
    is_failure = (stat.sets_done < stat.entry.target_sets) or stat.below_min
    if count_failures:
        cur.consecutive_failures = (prev.consecutive_failures + 1) if is_failure else 0
    else:
        cur.consecutive_failures = prev.consecutive_failures
    if reset_stagnant:
        cur.stagnant_weeks = 0
    elif update_stagnant:
        if is_failure:
            cur.stagnant_weeks = prev.stagnant_weeks
        elif (
            prev.last_e1rm is not None
            and stat.max_e1rm is not None
            and stat.max_e1rm <= round(prev.last_e1rm, 1) + 0.05
        ):
            cur.stagnant_weeks = prev.stagnant_weeks + 1
        else:
            cur.stagnant_weeks = 0
    else:
        cur.stagnant_weeks = prev.stagnant_weeks
    if stat.max_e1rm is not None:
        cur.last_e1rm = max(prev.last_e1rm or 0.0, stat.max_e1rm)
    else:
        cur.last_e1rm = prev.last_e1rm
    if stat.actual_weight is not None:
        cur.last_weight_kg = stat.actual_weight
    else:
        cur.last_weight_kg = prev.last_weight_kg
    state.exercise_states[eid] = cur


def _next_day_of(plan: WeekPlan, log_day_index: int) -> WorkoutDay:
    if not plan.days:
        return WorkoutDay(day_index=1, title="Тренировка", exercises=[])
    days = sorted(plan.days, key=lambda d: d.day_index)
    indices = [d.day_index for d in days]
    if log_day_index in indices and log_day_index != indices[-1]:
        return next(d for d in days if d.day_index > log_day_index).model_copy(deep=True)
    return days[0].model_copy(deep=True)


def adapt(
    log: WorkoutLog,
    plan: WeekPlan,
    state: PlanState,
    profile: UserProfile,
    retrieval: Any = None,
    llm: Any = None,
    history: list[WorkoutLog] | None = None,
) -> AdaptationResult:
    """Адаптирует следующую тренировку по логу (A-4/A-5).

    Мутирует переданный `state` (PlanState) — сохраните его в хранилище.
    Возвращает AdaptationResult с next_day, changes, summary, flags, citations.
    """
    catalog = _catalog()
    stats = [_analyze(entry) for entry in log.entries]
    prev_state = state.model_copy(deep=True)
    excluded_tags = injury_load_tags(profile.injuries)

    log_date = _parse_date(log.date)
    prev_log_date = _parse_date(prev_state.last_log_at)
    gap_days = (log_date - prev_log_date).days if log_date and prev_log_date else None
    low_readiness = (
        log.readiness.sleep_quality <= 2 or log.readiness.energy <= 2 or log.readiness.soreness >= 4
    )
    any_pain = any(s.entry.pain for s in stats)
    pain_locations = [s.entry.pain_location or "" for s in stats if s.entry.pain]
    return_mode = gap_days is not None and gap_days > 7

    next_day = _next_day_of(plan, log.day_index)
    changes: list[Change] = []
    flags: list[str] = []
    citations: list[str] = []
    summary = ""

    if any_pain:
        if "see_doctor" not in flags:
            flags.append("see_doctor")
        pain_tags = set(excluded_tags)
        for loc in pain_locations:
            pain_tags |= _location_tags(loc)
        reason_for_subs = _reason_for_location(pain_locations[0] if pain_locations else None)
        replacements: dict[str, str] = {}
        for stat in stats:
            entry = stat.entry
            if entry.pain:
                loc = entry.pain_location
                loc_tags = _location_tags(loc) | excluded_tags
                change, new_id = _replace_change(
                    stat, catalog, retrieval, profile, loc_tags, _reason_for_location(loc)
                )
                changes.append(change)
                if new_id:
                    replacements[entry.exercise_id] = new_id
                _update_entry_state(state, prev_state, stat, count_failures=False, update_stagnant=False)
            else:
                old_w = entry.target_weight_kg
                changes.append(
                    Change(
                        exercise_id=entry.exercise_id,
                        exercise_name=str((catalog.get(entry.exercise_id) or {}).get("name_ru") or entry.exercise_id),
                        change_type="hold",
                        field="target_weight_kg",
                        old_value=old_w,
                        new_value=old_w,
                        reason=f"Боль в области «{pain_locations[0] if pain_locations else 'не указана'}»: "
                        "нагрузку не повышаем, вес оставляем прежним.",
                    )
                )
                _update_entry_state(state, prev_state, stat, count_failures=False, update_stagnant=False)
        # заменяем в next_day те же упражнения, если они там встречаются
        for pe in next_day.exercises:
            if pe.exercise_id in replacements:
                new_id = replacements[pe.exercise_id]
                changed = _replacement_exercise(pe, new_id, catalog.get(new_id, {}))
                for attr in ("exercise_id", "name_ru", "sets", "rep_min", "rep_max", "rest_sec",
                             "target_weight_kg", "rir", "target_reps", "note", "technique_short"):
                    setattr(pe, attr, getattr(changed, attr))
        next_day = _sanitize_next_day(next_day, pain_tags, catalog, retrieval, profile, reason_for_subs)
        locs = ", ".join(sorted(set(pain_locations))) or "не указана"
        summary = (
            f"Зафиксирована боль ({locs}): замен выполнено {sum(1 for c in changes if c.change_type == 'replace')}, "
            "повышения нагрузки нет. Если боль сохраняется — обратитесь к врачу."
        )
        repeat_pain = False
        if history:
            for prev_log in history:
                for prev_entry in prev_log.entries:
                    if prev_entry.pain and prev_entry.pain_location and prev_entry.pain_location in pain_locations:
                        repeat_pain = True
        if repeat_pain:
            summary += (
                f" Боль в области «{locs}» повторяется — обратитесь к врачу и не тренируйте эту зону "
                "до консультации."
            )
        citations = _kb_citations([d for loc in pain_locations for d in _doc_for_location(loc)] or ["pain_red_flags"])

    elif low_readiness:
        if "deload_week" not in flags:
            flags.append("deload_week")
        r = log.readiness
        for stat in stats:
            entry = stat.entry
            name = str((catalog.get(entry.exercise_id) or {}).get("name_ru") or entry.exercise_id)
            w = entry.target_weight_kg
            readiness_text = f"сон {r.sleep_quality}, крепатура {r.soreness}, энергия {r.energy}"
            if w is not None and w > 0:
                new_w = _decrease_weight_value(w)
                changes.append(
                    Change(
                        exercise_id=entry.exercise_id,
                        exercise_name=name,
                        change_type="decrease_weight",
                        field="target_weight_kg",
                        old_value=w,
                        new_value=new_w,
                        reason=(
                            f"Низкая готовность ({readiness_text}): снижаем вес на 10% "
                            f"({_fmt(w)} → {_fmt(new_w)} кг), тренировка с RPE ≤ 7, без повышений."
                        ),
                    )
                )
            else:
                changes.append(
                    Change(
                        exercise_id=entry.exercise_id,
                        exercise_name=name,
                        change_type="hold",
                        field="target_weight_kg",
                        old_value=w,
                        new_value=w,
                        reason=(
                            f"Низкая готовность ({readiness_text}): вес не меняем, тренировка с RPE ≤ 7 "
                            "и без повышений."
                        ),
                    )
                )
            _update_entry_state(state, prev_state, stat, count_failures=False, update_stagnant=False)
        for pe in next_day.exercises:
            if pe.target_weight_kg is not None and pe.target_weight_kg > 0:
                pe.target_weight_kg = _decrease_weight_value(pe.target_weight_kg)
        state.last_deload_at = log.date or state.last_deload_at
        summary = (
            "Низкая готовность организма: разгрузочная тренировка — вес снижен на 10%, "
            "RPE ≤ 7, повышения нагрузки нет."
        )
        citations = _kb_citations(["sleep", "deload", "stress_and_recovery"])

    elif return_mode:
        if "return_week" not in flags:
            flags.append("return_week")
        gap_value = int(gap_days or 0)
        for stat in stats:
            entry = stat.entry
            name = str((catalog.get(entry.exercise_id) or {}).get("name_ru") or entry.exercise_id)
            w = entry.target_weight_kg
            if w is not None and w > 0:
                new_w = _decrease_weight_value(w)
                changes.append(
                    Change(
                        exercise_id=entry.exercise_id,
                        exercise_name=name,
                        change_type="decrease_weight",
                        field="target_weight_kg",
                        old_value=w,
                        new_value=new_w,
                        reason=(
                            f"Перерыв {gap_value} дней: возврат после перерыва, снижаем вес на 10% "
                            f"({_fmt(w)} → {_fmt(new_w)} кг)."
                        ),
                    )
                )
            old_sets = entry.target_sets
            new_sets = max(1, old_sets - 1)
            changes.append(
                Change(
                    exercise_id=entry.exercise_id,
                    exercise_name=name,
                    change_type="change_sets",
                    field="sets",
                    old_value=old_sets,
                    new_value=new_sets,
                    reason=(
                        f"Перерыв {gap_value} дней: возврат после перерыва — убираем 1 подход "
                        f"({old_sets} → {new_sets}). Первую неделю прогрессия не назначается."
                    ),
                )
            )
            _update_entry_state(state, prev_state, stat, count_failures=True, update_stagnant=False)
        for pe in next_day.exercises:
            if pe.target_weight_kg is not None and pe.target_weight_kg > 0:
                pe.target_weight_kg = _decrease_weight_value(pe.target_weight_kg)
            pe.sets = max(1, pe.sets - 1)
        summary = (
            f"Возврат после перерыва {gap_value} дней: вес снижен на 10%, минус 1 подход "
            "на первую неделю, прогрессия не назначается."
        )
        citations = _kb_citations(["missed_workouts_and_illness", "deload"])

    else:
        calendar_deload = False
        last_deload = _parse_date(prev_state.last_deload_at)
        if last_deload is not None and log_date is not None and (log_date - last_deload).days >= 28:
            calendar_deload = True

        personal_deload = [
            (prev_state.exercise_states.get(s.entry.exercise_id) or ExerciseState()).consecutive_failures >= 2
            and ((s.sets_done < s.entry.target_sets) or s.below_min)
            for s in stats
        ]
        any_deload = calendar_deload or any(personal_deload)
        seen_types: set[str] = set()

        for idx, stat in enumerate(stats):
            entry = stat.entry
            eid = entry.exercise_id
            ex = catalog.get(eid) or {}
            name = str(ex.get("name_ru") or eid)
            w = entry.target_weight_kg
            prev_es = prev_state.exercise_states.get(eid) or ExerciseState()
            if personal_deload[idx] or calendar_deload:
                if "deload_week" not in flags:
                    flags.append("deload_week")
                if w is not None and w > 0:
                    new_w = _decrease_weight_value(w)
                    change = Change(
                        exercise_id=eid,
                        exercise_name=name,
                        change_type="deload",
                        field="target_weight_kg",
                        old_value=w,
                        new_value=new_w,
                        reason=(
                            "Две неудачи подряд / пора на разгрузку: снижаем вес на 10% "
                            f"({_fmt(w)} → {_fmt(new_w)} кг) на одну неделю, RPE ≤ 7."
                        ),
                    )
                else:
                    change = Change(
                        exercise_id=eid,
                        exercise_name=name,
                        change_type="deload",
                        field="target_weight_kg",
                        old_value=w,
                        new_value=w,
                        reason="Пора на разгрузку: снижаем нагрузку на неделю, RPE ≤ 7, без повышений.",
                    )
                changes.append(change)
                seen_types.add("deload")
                state.last_deload_at = log.date or state.last_deload_at
                _update_entry_state(state, prev_state, stat)
                continue

            if any_deload:
                if w is not None:
                    change = Change(
                        exercise_id=eid,
                        exercise_name=name,
                        change_type="hold",
                        field="target_weight_kg",
                        old_value=w,
                        new_value=w,
                        reason=(
                            "На этой неделе разгрузка (deload): повышения веса нет, "
                            f"оставляем {_fmt(w)} кг и прежнюю цель."
                        ),
                    )
                else:
                    change = Change(
                        exercise_id=eid,
                        exercise_name=name,
                        change_type="hold",
                        field="target_weight_kg",
                        old_value=w,
                        new_value=w,
                        reason="На этой неделе разгрузка (deload): повышения нагрузки нет.",
                    )
                changes.append(change)
                seen_types.add("hold")
                _update_entry_state(state, prev_state, stat, update_stagnant=False)
                continue

            # --- обычные правила ------------------------------------------
            success_top = stat.all_sets_done and stat.hit_top and stat.avg_rpe <= 8.0
            success_not_top = (
                stat.all_sets_done
                and not stat.hit_top
                and not stat.below_min
                and stat.avg_rpe <= 9.0
            )

            if success_top:
                if w is None:
                    is_bodyweight = set(ex.get("equipment") or []) <= {"bodyweight"}
                    base_reps = stat.min_reps if stat.min_reps is not None else entry.target_rep_min
                    new_target = min(entry.target_rep_max, base_reps + 1)
                    if is_bodyweight and new_target > base_reps:
                        change = Change(
                            exercise_id=eid,
                            exercise_name=name,
                            change_type="increase_reps",
                            field="target_reps",
                            old_value=base_reps,
                            new_value=new_target,
                            reason=(
                                f"Все подходы на верхней границе при RPE {stat.avg_rpe:.1f}: "
                                f"с собственным весом добавляем повтор — цель {base_reps} → {new_target}."
                            ),
                        )
                    else:
                        change = Change(
                            exercise_id=eid,
                            exercise_name=name,
                            change_type="hold",
                            field="target_weight_kg",
                            old_value=None,
                            new_value=None,
                            reason=(
                                "Все подходы на верхней границе, но рабочий вес ещё не зафиксирован: "
                                "в следующий раз подберите вес и запишите его в лог."
                            ),
                        )
                else:
                    new_w = _increase_weight_value(w, ex)
                    if new_w > w + 1e-9:
                        change = Change(
                            exercise_id=eid,
                            exercise_name=name,
                            change_type="increase_weight",
                            field="target_weight_kg",
                            old_value=w,
                            new_value=new_w,
                            reason=(
                                f"Все подходы на верхней границе при RPE {stat.avg_rpe:.1f}: "
                                f"повышаем вес {_fmt(w)} → {_fmt(new_w)} кг ({_zone_label(ex)})."
                            ),
                        )
                    else:
                        base_reps = stat.min_reps if stat.min_reps is not None else entry.target_rep_min
                        new_target = min(entry.target_rep_max, base_reps + 1)
                        change = Change(
                            exercise_id=eid,
                            exercise_name=name,
                            change_type="increase_reps",
                            field="target_reps",
                            old_value=base_reps,
                            new_value=new_target,
                            reason=(
                                "Шаг веса слишком мал для безопасного повышения: добавляем повтор "
                                f"({base_reps} → {new_target})."
                            ),
                        )
                changes.append(change)
                seen_types.add(change.change_type)

            elif success_not_top:
                base_reps = stat.min_reps if stat.min_reps is not None else entry.target_rep_min
                current = base_reps
                new_target = min(entry.target_rep_max, current + 1)
                change = Change(
                    exercise_id=eid,
                    exercise_name=name,
                    change_type="increase_reps",
                    field="target_reps",
                    old_value=current,
                    new_value=new_target,
                    reason=(
                        f"Подходы выполнены не на верхней границе (RPE {stat.avg_rpe:.1f}): "
                        f"добавляем повтор — цель {current} → {new_target}, вес "
                        f"{_fmt(w) + ' кг' if w is not None else 'собственный'} сохраняем."
                    ),
                )
                changes.append(change)
                seen_types.add("increase_reps")

            elif prev_es.stagnant_weeks >= 3:
                old_range = f"{entry.target_rep_min}-{entry.target_rep_max}"
                if entry.target_rep_max <= 8:
                    new_range = "8-12"
                elif entry.target_rep_max <= 12:
                    new_range = "5-8"
                else:
                    new_range = "8-12"
                change = Change(
                    exercise_id=eid,
                    exercise_name=name,
                    change_type="rotate_reps",
                    field="rep_range",
                    old_value=old_range,
                    new_value=new_range,
                    reason=(
                        f"Плато 3 недели: меняем схему повторов {old_range} → {new_range}, "
                        "чтобы дать новый стимул; вес не повышаем."
                    ),
                )
                changes.append(change)
                seen_types.add("rotate_reps")

            else:
                if stat.below_min:
                    reason = (
                        f"Не все повторы (есть подходы ниже {entry.target_rep_min}): "
                        f"оставляем вес {_fmt(w) + ' кг' if w is not None else 'собственный вес'} "
                        "и прежнюю цель."
                    )
                elif stat.avg_rpe >= 9.5:
                    reason = (
                        f"Высокая нагрузка (RPE {stat.avg_rpe:.1f}): "
                        f"оставляем вес {_fmt(w) + ' кг' if w is not None else 'собственный вес'}, цель прежняя."
                    )
                elif not stat.all_sets_done:
                    reason = (
                        f"Выполнено подходов {stat.sets_done} из {entry.target_sets}: "
                        "нагрузку не повышаем, цель прежняя."
                    )
                else:
                    reason = (
                        f"Высокая нагрузка (RPE {stat.avg_rpe:.1f}): удерживаем вес "
                        f"{_fmt(w) + ' кг' if w is not None else 'собственный вес'} без повышения."
                    )
                change = Change(
                    exercise_id=eid,
                    exercise_name=name,
                    change_type="hold",
                    field="target_weight_kg",
                    old_value=w,
                    new_value=w,
                    reason=reason,
                )
                changes.append(change)
                seen_types.add("hold")

            _update_entry_state(
                state,
                prev_state,
                stat,
                count_failures=True,
                update_stagnant=True,
                reset_stagnant=(changes[-1].change_type in {"rotate_reps", "increase_weight", "increase_reps"}),
            )

        next_day = _apply_changes_to_day_internal(next_day, changes, catalog)
        # Если по плану была запланирована разгрузка — снижаем вес и в остальных упражнениях next_day
        if any_deload:
            for pe in next_day.exercises:
                if pe.target_weight_kg is not None and pe.target_weight_kg > 0:
                    pe.target_weight_kg = _decrease_weight_value(pe.target_weight_kg)

        n_inc = sum(1 for c in changes if c.change_type == "increase_weight")
        n_rep = sum(1 for c in changes if c.change_type == "increase_reps")
        n_hold = sum(1 for c in changes if c.change_type == "hold")
        n_del = sum(1 for c in changes if c.change_type == "deload")
        n_rot = sum(1 for c in changes if c.change_type == "rotate_reps")
        parts = [f"Проанализировано упражнений: {len(stats)}."]
        if n_inc:
            parts.append(f"Повышение веса: {n_inc}.")
        if n_rep:
            parts.append(f"Добавление повторов: {n_rep}.")
        if n_rot:
            parts.append(f"Ротация схемы повторов (плато): {n_rot}.")
        if n_del:
            parts.append(f"Разгрузка: {n_del}.")
        if n_hold:
            parts.append(f"Удержание нагрузки: {n_hold}.")
        if not any([n_inc, n_rep, n_hold, n_del, n_rot]):
            parts.append("Изменений нет.")
        if "deload_week" in flags:
            parts.append("На неделе разгрузка: RPE ≤ 7, повышений нет.")
        summary = " ".join(parts)

        if "deload_week" in flags:
            citations = _kb_citations(["deload", "plateau"])
        elif "rotate_reps" in seen_types:
            citations = _kb_citations(["plateau", "double_progression", "progressive_overload"])
        elif "increase_weight" in seen_types or "increase_reps" in seen_types:
            citations = _kb_citations(["progressive_overload", "double_progression"])
            if "hold" in seen_types:
                citations = _kb_citations(citations + ["rir_rpe"])
        else:
            citations = _kb_citations(["rir_rpe"])

    state.last_log_at = log.date or state.last_log_at
    flags = list(dict.fromkeys(flags))
    citations = _kb_citations(citations)
    if not summary:
        summary = f"Обработано упражнений: {len(stats)}."

    return AdaptationResult(
        next_day=next_day,
        changes=changes,
        summary=summary,
        flags=flags,
        citations=citations,
    )


def _apply_changes_to_day_internal(
    day: WorkoutDay,
    changes: list[Change],
    catalog: dict[str, dict[str, Any]],
) -> WorkoutDay:
    return apply_changes_to_day(day, changes, catalog)
