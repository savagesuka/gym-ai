"""Генератор плана питания: подбор меню под КБЖУ и ограничения (A-8)."""

from __future__ import annotations

import random
import zlib
from typing import Any

from ..data_access import load_meals, load_products
from ..domain.nutrition import calc_profile_preview
from ..schemas import DayMenu, Meal, NutritionPlan, UserProfile

DISCLAIMER = (
    "Это общие рекомендации, а не медицинская диета; при хронических заболеваниях, "
    "беременности и кормлении грудью согласуйте рацион с врачом."
)
_GOAL_KB_QUERY = {
    "cut": "похудение дефицит калорий белок",
    "maintain": "поддержание веса калории",
    "bulk": "набор мышечной массы профицит",
}
_SLOT_SHARES = {"breakfast": 0.25, "lunch": 0.35, "dinner": 0.30}
_SNACK_SHARE = 0.10


def _totals(meals: list[Meal]) -> dict[str, float]:
    return {
        "kcal": round(sum(m.kcal for m in meals), 1),
        "protein_g": round(sum(m.protein_g for m in meals), 1),
        "fat_g": round(sum(m.fat_g for m in meals), 1),
        "carbs_g": round(sum(m.carbs_g for m in meals), 1),
    }


def filter_meals(profile: UserProfile, meals: list[Meal], products: dict[str, dict[str, Any]]) -> list[Meal]:
    """Фильтр блюд по диетическим ограничениям и нелюбимым продуктам."""
    required = [tag for tag in (profile.dietary or []) if tag]
    dislikes = [d.strip().lower() for d in (profile.disliked_products or []) if d and d.strip()]
    result: list[Meal] = []
    for meal in meals:
        if any(tag not in meal.tags for tag in required):
            continue
        bad = False
        for ing in meal.ingredients:
            product = products.get(ing.product_id) or {}
            haystack = f"{ing.product_id} {product.get('name_ru', '')}".lower()
            if any(term in haystack for term in dislikes):
                bad = True
                break
        if not bad:
            result.append(meal)
    return result


def _kb_citations(retrieval: Any, profile: UserProfile) -> list[str]:
    if retrieval is None:
        return []
    queries = [_GOAL_KB_QUERY[profile.goal], "белки жиры углеводы"]
    if profile.dietary:
        queries.append("особые рационы вегетарианство без лактозы")
    ids: list[str] = []
    for query in queries:
        try:
            docs = retrieval.find_knowledge(query, k=2) or []
        except Exception:
            docs = []
        for doc in docs:
            meta = getattr(doc, "metadata", {}) or {}
            doc_id = str(meta.get("doc_id") or getattr(doc, "id", ""))
            if doc_id and doc_id not in ids:
                ids.append(doc_id)
    return ids[:5]


def _guidance_text(profile: UserProfile, calcs: Any) -> str:
    goal_text = {"cut": "похудение", "maintain": "поддержание веса", "bulk": "набор массы"}[profile.goal]
    return (
        f"Цель — {goal_text}: ориентир {calcs.target_kcal:.0f} ккал в сутки, "
        f"белок {calcs.protein_g:.0f} г, жиры {calcs.fat_g:.0f} г, углеводы {calcs.carbs_g:.0f} г. "
        "Распределите белок на 3–4 приёма пищи по 25–40 г, пейте воду в течение дня и "
        "взвешивайтесь 1–2 раза в неделю в одинаковых условиях. Меню — шаблон: заменяйте блюда "
        "на равные по калориям и белку."
    )


def _llm_guidance(llm: Any, guidance: str, citations: list[str]) -> str:
    if llm is None or getattr(llm, "provider", "mock") == "mock":
        return guidance
    try:
        text = llm.chat(
            [
                {
                    "role": "system",
                    "content": "Ты — нутрициолог-ассистент. Сформулируй 3–4 практических совета на русском "
                    "без медицинских обещаний, опираясь только на факты ниже.",
                },
                {"role": "user", "content": f"{guidance}\nИсточники: {', '.join(citations)}"},
            ]
        )
        text = (text or "").strip()
        return text if text else guidance
    except Exception:
        return guidance


def _select_day(
    rng: random.Random,
    by_type: dict[str, list[Meal]],
    target_kcal: float,
    target_protein: float,
    snack_count: int,
    prev_slot_ids: dict[str, str],
    attempts: int = 400,
    allow_snack_repeats: bool = False,
) -> list[Meal]:
    slot_types: list[str] = ["breakfast", "lunch", "dinner"] + ["snack"] * snack_count
    available = [(slot, by_type.get(slot) or []) for slot in slot_types]
    slots = [(slot, options) for slot, options in available if options]
    if not slots:
        return []
    best: tuple[float, list[Meal]] | None = None
    for _ in range(attempts):
        chosen: list[Meal] = []
        used: set[str] = set()
        for slot, options in slots:
            if slot == "snack" and allow_snack_repeats:
                pool = [m for m in options if m.id != prev_slot_ids.get(slot)] or list(options)
            else:
                pool = [m for m in options if m.id not in used and m.id != prev_slot_ids.get(slot)]
                if not pool:
                    pool = [m for m in options if m.id not in used] or list(options)
            meal = rng.choice(pool)
            chosen.append(meal)
            used.add(meal.id)
        totals = _totals(chosen)
        kcal_err = abs(totals["kcal"] - target_kcal) / max(1.0, target_kcal)
        prot_err = abs(totals["protein_g"] - target_protein) / max(1.0, target_protein)
        objective = kcal_err + 0.6 * prot_err
        if best is None or objective < best[0]:
            best = (objective, chosen)
    return best[1] if best else []


def _objective(meals: list[Meal], target_kcal: float, target_protein: float) -> float:
    totals = _totals(meals)
    kcal_dev = abs(totals["kcal"] - target_kcal) / max(1.0, target_kcal)
    prot_dev = abs(totals["protein_g"] - target_protein) / max(1.0, target_protein)
    return kcal_dev + 0.6 * prot_dev


def _select_extreme_day(
    rng: random.Random,
    by_type: dict[str, list[Meal]],
    target_kcal: float,
    target_protein: float,
    attempts: int = 120,
) -> list[Meal]:
    """Подбор для очень высокой калорийности (крупный набор): до 2 доп. приёмов пищи
    и повторяющиеся перекусы, инициализация случайным поиском + локальное улучшение."""
    breakfast_opts = by_type.get("breakfast") or []
    lunch_opts = by_type.get("lunch") or []
    dinner_opts = by_type.get("dinner") or []
    snack_opts = by_type.get("snack") or []
    if not (breakfast_opts and lunch_opts and dinner_opts):
        return []
    snack_count = 5 if snack_opts else 0
    best_overall: tuple[float, list[Meal]] | None = None
    for extra_count in (0, 1, 2):
        slots: list[tuple[str, list[Meal]]] = [
            ("breakfast", breakfast_opts),
            ("lunch", lunch_opts),
            ("dinner", dinner_opts),
        ]
        slots += [("snack", snack_opts)] * snack_count
        slots += [("extra", lunch_opts + dinner_opts)] * extra_count
        init_best: tuple[float, list[Meal]] | None = None
        for _ in range(attempts):
            chosen = [rng.choice(options) for _slot, options in slots]
            obj = _objective(chosen, target_kcal, target_protein)
            if init_best is None or obj < init_best[0]:
                init_best = (obj, chosen)
        if init_best is None:
            continue
        obj, chosen = init_best
        improved = True
        while improved:
            improved = False
            for idx, (_slot, options) in enumerate(slots):
                current = chosen[idx]
                for cand in options:
                    if cand.id == current.id:
                        continue
                    trial = list(chosen)
                    trial[idx] = cand
                    trial_obj = _objective(trial, target_kcal, target_protein)
                    if trial_obj < obj - 1e-9:
                        obj, chosen = trial_obj, trial
                        improved = True
        if best_overall is None or obj < best_overall[0]:
            best_overall = (obj, chosen)
    return best_overall[1] if best_overall else []


def build_nutrition_plan(
    profile: UserProfile,
    retrieval: Any = None,
    llm: Any = None,
    *,
    meals_path: str | None = None,
    products_path: str | None = None,
) -> NutritionPlan:
    """Собирает план питания на 7 дней под цель и ограничения профиля."""
    raw_products = load_products(products_path) if products_path else load_products()
    products = {p["id"]: p for p in raw_products}
    raw_meals = load_meals(meals_path) if meals_path else load_meals()
    all_meals = [Meal.model_validate(m) for m in raw_meals]
    allowed = filter_meals(profile, all_meals, products)

    by_type: dict[str, list[Meal]] = {}
    for meal in allowed:
        by_type.setdefault(meal.meal_type, []).append(meal)
    for items in by_type.values():
        items.sort(key=lambda m: m.id)

    calcs = calc_profile_preview(profile)
    seed = 42 + zlib.crc32(profile.user_id.encode("utf-8"))
    rng = random.Random(seed % (2**31))

    days: list[DayMenu] = []
    prev_ids: dict[str, str] = {}
    max_kcal_dev = 0.0
    max_prot_dev = 0.0
    for day_index in range(1, 8):
        best_chosen: list[Meal] = []
        best_obj: float | None = None
        best_kcal_dev = 1.0
        for snack_count in (1, 2, 3):
            if not by_type.get("snack") and snack_count > 1:
                continue
            chosen = _select_day(
                rng, by_type, calcs.target_kcal, calcs.protein_g, snack_count, prev_ids
            )
            if not chosen:
                continue
            totals = _totals(chosen)
            kcal_dev = abs(totals["kcal"] - calcs.target_kcal) / max(1.0, calcs.target_kcal)
            prot_dev = abs(totals["protein_g"] - calcs.protein_g) / max(1.0, calcs.protein_g)
            objective = kcal_dev + 0.6 * prot_dev
            if best_obj is None or objective < best_obj:
                best_obj = objective
                best_chosen = chosen
                best_kcal_dev = kcal_dev
        if best_kcal_dev > 0.10 and by_type.get("snack") and profile.goal == "bulk":
            # Экстремально высокий калораж (крупный набор): до 2 дополнительных приёмов пищи
            # и повторяющиеся перекусы — иначе меню физически не добирает норму.
            extreme = _select_extreme_day(rng, by_type, calcs.target_kcal, calcs.protein_g)
            if extreme:
                objective = _objective(extreme, calcs.target_kcal, calcs.protein_g)
                if best_obj is None or objective < best_obj:
                    best_obj = objective
                    best_chosen = extreme
        if not best_chosen:
            days.append(DayMenu(day_index=day_index, meals=[], totals={}))
            continue
        for meal in best_chosen:
            prev_ids[meal.meal_type] = meal.id
        totals = _totals(best_chosen)
        kcal_dev = abs(totals["kcal"] - calcs.target_kcal) / max(1.0, calcs.target_kcal)
        prot_dev = abs(totals["protein_g"] - calcs.protein_g) / max(1.0, calcs.protein_g)
        max_kcal_dev = max(max_kcal_dev, kcal_dev)
        max_prot_dev = max(max_prot_dev, prot_dev)
        days.append(DayMenu(day_index=day_index, meals=best_chosen, totals=totals))

    notes_parts = [DISCLAIMER]
    if profile.dietary:
        notes_parts.append(f"Учтены ограничения в питании: {', '.join(profile.dietary)}.")
    if profile.disliked_products:
        notes_parts.append(f"Исключены продукты: {', '.join(profile.disliked_products)}.")
    if profile.medical_notes:
        notes_parts.append(
            f"Медицинские заметки ({', '.join(profile.medical_notes)}): рацион согласуйте с врачом, "
            "агрессивный дефицит не применяется."
        )
    if not allowed or any(not d.meals for d in days):
        notes_parts.append(
            "Для части приёмов пищи не нашлось блюд под ограничения — дополните меню продуктами "
            "из разрешённых или ослабьте ограничения."
        )
    if max_kcal_dev > 0.10 or max_prot_dev > 0.15:
        calcs_line = calc_profile_preview(profile)
        if profile.goal == "bulk":
            notes_parts.append(
                "Меню близко к цели по калориям, но для набора может не хватать объёма: "
                f"добавьте порцию углеводов/белка (ориентир {calcs_line.target_kcal:.0f} ккал)."
            )
        else:
            notes_parts.append(
                "Меню подобрано максимально близко к цели по КБЖУ; при необходимости добавьте "
                "порцию белка или углеводов, ориентируясь на цифры выше."
            )
    if profile.goal == "cut":
        notes_parts.append("Держите умеренный дефицит и не опускайте калории ниже безопасного минимума.")

    citations = _kb_citations(retrieval, profile)
    guidance = _guidance_text(profile, calcs)
    guidance_final = _llm_guidance(llm, guidance, citations)
    notes_parts.append(guidance_final)

    return NutritionPlan(
        user_id=profile.user_id,
        goal=profile.goal,
        bmr=calcs.bmr,
        tdee=calcs.tdee,
        calories=calcs.target_kcal,
        protein_g=calcs.protein_g,
        fat_g=calcs.fat_g,
        carbs_g=calcs.carbs_g,
        days=days,
        notes=" ".join(notes_parts),
        citations=citations,
    )


def swap_meal(
    plan: NutritionPlan,
    profile: UserProfile,
    day_index: int,
    meal_index: int,
    retrieval: Any = None,
    llm: Any = None,
) -> NutritionPlan:
    """Замена блюда в дне на альтернативу того же типа с близким КБЖУ."""
    new_plan = plan.model_copy(deep=True)
    day = next((d for d in new_plan.days if d.day_index == day_index), None)
    if day is None or not (0 <= meal_index < len(day.meals)):
        return new_plan
    current = day.meals[meal_index]
    products = {p["id"]: p for p in load_products()}
    allowed = filter_meals(profile, [Meal.model_validate(m) for m in load_meals()], products)
    day_ids = {m.id for m in day.meals}
    candidates = [m for m in allowed if m.meal_type == current.meal_type and m.id not in day_ids]
    if not candidates:
        return new_plan
    target = {
        "kcal": new_plan.calories,
        "protein_g": new_plan.protein_g,
    }

    def score(meal: Meal) -> tuple[float, str]:
        trial = list(day.meals)
        trial[meal_index] = meal
        tot = _totals(trial)
        kcal_diff = abs(meal.kcal - current.kcal) / max(1.0, current.kcal)
        err = abs(tot["kcal"] - target["kcal"]) / max(1.0, target["kcal"]) + 0.35 * (
            abs(tot["protein_g"] - target["protein_g"]) / max(1.0, target["protein_g"])
        )
        over = 0.0 if kcal_diff <= 0.15 else kcal_diff
        return (over, err, meal.id)

    best = min(candidates, key=score)
    day.meals[meal_index] = best
    day.totals = _totals(day.meals)
    new_plan.notes = new_plan.notes + f" Блюдо заменено: {current.name} → {best.name}."
    return new_plan
