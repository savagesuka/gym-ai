"""Русские подписи и справочные данные для UI (без бизнес-логики)."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from typing import Any

from ..data_access import load_exercises, load_kb_chunks, load_products, load_taxonomy
from ..schemas import Change

GOAL_RU = {"cut": "Похудение", "maintain": "Поддержание", "bulk": "Набор массы"}
GOAL_DESC = {
    "cut": "умеренный дефицит калорий и сохранение мышц",
    "maintain": "поддержание веса и постепенное улучшение формы",
    "bulk": "небольшой профицит калорий и рост силовых",
}
GOAL_EMOJI = {"cut": "✨", "maintain": "⚖️", "bulk": "💪"}
EXPERIENCE_RU = {"beginner": "Новичок", "intermediate": "Средний уровень", "advanced": "Продвинутый"}
PLACE_RU = {"gym": "Зал", "home": "Дом"}
ACTIVITY_RU = {
    "sedentary": "Сидячий образ жизни",
    "light": "Лёгкая активность",
    "moderate": "Средняя активность",
    "high": "Высокая активность",
}
SEX_RU = {"male": "Мужской", "female": "Женский"}
VARIANT_RU = {"conservative": "Щадящий", "balanced": "Сбалансированный", "intense": "Интенсивный"}
VARIANT_DESC = {
    "conservative": "меньше объёма, больше запас повторов — мягкий вход",
    "balanced": "сбалансированный объём и интенсивность",
    "intense": "больше объёма и меньше запас повторов",
}
VARIANT_EMOJI = {"conservative": "🌿", "balanced": "⚖️", "intense": "🔥"}
MEAL_TYPE_RU = {"breakfast": "Завтрак", "lunch": "Обед", "dinner": "Ужин", "snack": "Перекус"}
MEAL_TYPE_EMOJI = {"breakfast": "🌅", "lunch": "🍽️", "dinner": "🌙", "snack": "🍏"}
MEAL_TYPE_ORDER = {"breakfast": 0, "lunch": 1, "dinner": 2, "snack": 3}

CHANGE_RU: dict[str, tuple[str, str]] = {
    "increase_weight": ("Вес вверх", "📈"),
    "increase_reps": ("Больше повторов", "🔁"),
    "hold": ("Удержание", "⏸️"),
    "decrease_weight": ("Вес вниз", "📉"),
    "deload": ("Разгрузка", "🪶"),
    "replace": ("Замена", "🔄"),
    "change_sets": ("Подходы", "🔢"),
    "rotate_reps": ("Ротация повторов", "🎯"),
    "no_change": ("Без изменений", "➖"),
}
CHANGE_TONE = {
    "increase_weight": "success",
    "increase_reps": "success",
    "hold": "info",
    "decrease_weight": "warning",
    "deload": "warning",
    "replace": "accent",
    "change_sets": "info",
    "rotate_reps": "accent",
    "no_change": "muted",
}
FLAGS_RU: dict[str, tuple[str, str, str]] = {
    "see_doctor": (
        "Обратитесь к врачу",
        "danger",
        "Зафиксирована боль. Не нагружайте эту зону; если боль сохраняется или усиливается — обратитесь к врачу.",
    ),
    "deload_week": (
        "Разгрузочная неделя",
        "warning",
        "Снижаем нагрузку на неделю: вес −10%, RPE ≤ 7, без повышений.",
    ),
    "return_week": (
        "Возврат после перерыва",
        "info",
        "Первая неделя после паузы: вес −10% и минус один подход, прогрессия не назначается.",
    ),
}
TOOL_RU = {
    "substitute_exercise": "Замена упражнения",
    "shift_days": "Перенос пропущенного дня",
    "return_protocol": "Возврат после перерыва",
    "generate_nutrition_plan": "План питания на 7 дней",
    "swap_meal": "Замена блюда",
    "calc_nutrition": "Расчёт КБЖУ",
    "get_progress": "Сводка прогресса",
    "generate_plan_options": "Новые варианты программы",
}
SPLIT_RU = {
    "full_body_2_days": "Full Body · 2 дня",
    "full_body_3_days": "Full Body · 3 дня",
    "upper_lower_full_3_days": "Upper / Lower / Full · 3 дня",
    "upper_lower_4_days": "Upper / Lower · 4 дня",
    "upper_lower_ppl_5_days": "Upper / Lower / PPL · 5 дней",
    "ppl_5_6_days": "Push / Pull / Legs · 6 дней",
}
PAIN_LOCATIONS = ["колено", "поясница", "плечо", "локоть", "запястье", "голеностоп", "другое"]
DIETARY_OPTIONS = ["vegetarian", "vegan", "lactose_free", "gluten_free", "halal"]
EQUIPMENT_GYM = [
    "barbell",
    "dumbbell",
    "machine",
    "cable",
    "bodyweight",
    "kettlebell",
    "bands",
    "pullup_bar",
    "bench",
]
EQUIPMENT_HOME = ["dumbbell", "bands", "pullup_bar", "bodyweight"]

CHAT_SUGGESTIONS = [
    "Замени присед из-за колена",
    "Заболел на неделю",
    "Почему изменился вес?",
    "Пересмотри питание",
    "Какой у меня прогресс?",
]


@lru_cache(maxsize=1)
def _taxonomy_maps() -> dict[str, dict[str, str]]:
    tax = load_taxonomy()
    groups = ("muscle_groups", "equipment", "patterns", "difficulty", "load_tags", "goals", "dietary_tags")
    result: dict[str, dict[str, str]] = {}
    for group in groups:
        items = tax.get(group) or []
        result[group] = {
            str(item["id"]): str(item.get("name_ru") or item["id"])
            for item in items
            if isinstance(item, dict) and item.get("id")
        }
    return result


def _lookup(group: str, item_id: str | None) -> str:
    if not item_id:
        return ""
    name = _taxonomy_maps()[group].get(str(item_id))
    return name or str(item_id).replace("_", " ")


def muscle_name(item_id: str | None) -> str:
    return _lookup("muscle_groups", item_id)


def equipment_name(item_id: str | None) -> str:
    return _lookup("equipment", item_id)


def pattern_name(item_id: str | None) -> str:
    return _lookup("patterns", item_id)


def difficulty_name(item_id: str | None) -> str:
    return _lookup("difficulty", item_id)


def load_tag_name(item_id: str | None) -> str:
    return _lookup("load_tags", item_id)


def dietary_name(item_id: str | None) -> str:
    return _lookup("dietary_tags", item_id)


def muscle_names(ids: list[str] | tuple[str, ...] | None) -> list[str]:
    return [muscle_name(x) for x in (ids or []) if x]


@lru_cache(maxsize=1)
def _product_map() -> dict[str, dict[str, Any]]:
    return {str(p["id"]): p for p in load_products()}


def product_name(product_id: str) -> str:
    product = _product_map().get(product_id)
    return str(product.get("name_ru")) if product else product_id.replace("_", " ")


@lru_cache(maxsize=1)
def _kb_title_map() -> dict[str, str]:
    titles: dict[str, str] = {}
    for chunk in load_kb_chunks():
        doc_id = str(chunk.get("doc_id") or "")
        if doc_id and doc_id not in titles:
            titles[doc_id] = str(chunk.get("title") or doc_id)
    return titles


def kb_title(doc_id: str | None) -> str:
    if not doc_id:
        return "—"
    return _kb_title_map().get(str(doc_id), str(doc_id))


@lru_cache(maxsize=1)
def exercise_map() -> dict[str, dict[str, Any]]:
    return {str(e["id"]): e for e in load_exercises()}


def exercise_info(exercise_id: str | None) -> dict[str, Any]:
    if not exercise_id:
        return {}
    return exercise_map().get(str(exercise_id), {})


def exercise_name(exercise_id: str | None, fallback: str = "") -> str:
    info = exercise_info(exercise_id)
    return str(info.get("name_ru") or fallback or exercise_id or "")


def split_title(split_name: str | None) -> str:
    raw = str(split_name or "").strip()
    if not raw:
        return "—"
    return SPLIT_RU.get(raw, raw.replace("_", " "))


def fmt_dec(value: float | int | None, digits: int = 1, unit: str = "") -> str:
    if value is None:
        return "—"
    text = f"{float(value):.{digits}f}".replace(".", ",")
    return f"{text} {unit}".strip() if unit else text


def plural_ru(value: int | float, one: str, few: str, many: str) -> str:
    n = abs(int(value))
    if n % 10 == 1 and n % 100 != 11:
        form = one
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        form = few
    else:
        form = many
    return f"{n} {form}"


def format_rest(seconds: int | None) -> str:
    sec = int(seconds or 0)
    if sec <= 0:
        return "—"
    if sec % 60 == 0:
        return f"{sec // 60} мин"
    return f"{sec} сек"


def format_weight(weight: float | None) -> str:
    if weight is None:
        return "подбор веса"
    if float(weight).is_integer():
        return f"{int(weight)} кг"
    return f"{float(weight):.1f} кг"


def format_number(value: float | int | None, digits: int = 0) -> str:
    if value is None:
        return "—"
    if digits <= 0:
        return f"{round(float(value)):,}".replace(",", " ")
    return f"{float(value):,.{digits}f}".replace(",", " ").replace(".", ",")


def format_date(raw: str | None) -> str:
    if not raw:
        return "—"
    try:
        d = date.fromisoformat(str(raw)[:10])
        return d.strftime("%d.%m.%Y")
    except ValueError:
        return str(raw)


def format_day_month(raw: str | None) -> str:
    if not raw:
        return "—"
    try:
        d = date.fromisoformat(str(raw)[:10])
        return d.strftime("%d.%m")
    except ValueError:
        return str(raw)


def week_label(raw: str | None) -> str:
    text = str(raw or "")
    if "-W" in text:
        year, week = text.split("-W", 1)
        return f"нед. {week} ({year})"
    return text or "—"


def _fmt_value(field: str, value: Any, new: bool = False) -> str:
    if field == "target_weight_kg":
        return format_weight(None if value is None else float(value))
    if field == "sets":
        if value is None:
            return "—"
        return plural_ru(int(value), "подход", "подхода", "подходов")
    if field in ("rep_min", "rep_max", "reps", "target_reps"):
        if value is None:
            return "—"
        return plural_ru(int(value), "повтор", "повтора", "повторов")
    if field in ("rep_range", "range"):
        return f"{value} повт."
    if field == "rir":
        return f"RIR {value}" if value is not None else "—"
    if field == "rest_sec":
        return format_rest(int(value)) if value is not None else "—"
    if field == "exercise_id":
        return exercise_name(str(value)) if value else "—"
    if value is None:
        return "—"
    return str(value)


def change_values(change: Change) -> tuple[str, str]:
    """Возвращает пару («было», «стало») для карточки изменения."""
    if change.change_type == "replace":
        old_name = exercise_name(
            str(change.old_value) if change.old_value else change.exercise_id,
            change.exercise_name,
        )
        new_name = exercise_name(str(change.new_value) if change.new_value else None)
        return old_name or change.exercise_name, new_name or str(change.new_value or "—")
    if change.change_type == "rotate_reps":
        old_value = change.old_value if change.old_value is not None else "—"
        return f"{old_value} повт.", f"{change.new_value} повт."
    old_text = _fmt_value(change.field, change.old_value)
    new_text = _fmt_value(change.field, change.new_value)
    if change.change_type == "hold" and change.field == "target_weight_kg" and change.old_value is None:
        return "свой вес", "свой вес"
    return old_text, new_text


def change_title(change: Change) -> str:
    if change.change_type == "replace":
        old_name, new_name = change_values(change)
        return f"{old_name} → {new_name}"
    return change.exercise_name or exercise_name(change.exercise_id)


def change_badge(change: Change) -> tuple[str, str, str]:
    label, icon = CHANGE_RU.get(change.change_type, (change.change_type, "•"))
    tone = CHANGE_TONE.get(change.change_type, "muted")
    if change.change_type == "increase_weight" and change.old_value is not None and change.new_value is not None:
        delta = float(change.new_value) - float(change.old_value)
        sign = "+" if delta >= 0 else "−"
        delta_text = f"{abs(delta):g}".replace(".", ",")
        label = f"Вес ↑ {sign}{delta_text} кг"
    return label, icon, tone
