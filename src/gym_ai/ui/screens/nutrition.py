"""Экран питания (U-5): цели КБЖУ, меню на неделю, замена блюда и смена цели."""

from __future__ import annotations

from datetime import date
from typing import Any

import streamlit as st

from gym_ai.schemas import DayMenu, Meal, NutritionPlan, UserProfile
from gym_ai.ui import components as C
from gym_ai.ui import labels as L
from gym_ai.ui import state as S


def _default_day(plan: NutritionPlan) -> int:
    today = date.today().isoweekday()
    available = [d.day_index for d in plan.days]
    if today in available:
        return today
    return min(available) if available else 1


def _generate(services: Any, user_id: str) -> None:
    try:
        with C.loading_block("Составляем меню на неделю…"):
            services.generate_nutrition_plan(user_id)
        st.session_state["nutrition_error"] = None
        S.invalidate_data_cache()
        st.rerun()
    except Exception as exc:
        st.session_state["nutrition_error"] = str(exc)
        st.rerun()


def _swap_meal(services: Any, user_id: str, day_index: int, meal_index: int) -> None:
    try:
        with C.loading_block("Подбираем замену блюда…"):
            before = services.get_nutrition_plan(user_id)
            before_id = None
            if before is not None:
                day = next((d for d in before.days if d.day_index == day_index), None)
                if day is not None and meal_index < len(day.meals):
                    before_id = day.meals[meal_index].id
            updated = services.swap_meal(user_id, day_index, meal_index)
        new_id = None
        day = next((d for d in updated.days if d.day_index == day_index), None)
        if day is not None and meal_index < len(day.meals):
            new_id = day.meals[meal_index].id
        st.session_state["nutrition_error"] = None
        if before_id is not None and new_id == before_id:
            st.session_state["nutrition_notice"] = (
                "Другого подходящего блюда этого типа с учётом ограничений не нашлось — оставили прежнее."
            )
        else:
            st.session_state["nutrition_notice"] = "Блюдо заменено — итоги дня пересчитаны."
        S.invalidate_data_cache()
        st.rerun()
    except Exception as exc:
        st.session_state["nutrition_error"] = str(exc)
        st.rerun()


def _meal_card_html(meal: Meal) -> str:
    meal_type = meal.meal_type
    ingredients = ", ".join(
        f"{L.product_name(ing.product_id)} — {ing.grams:g} г" for ing in meal.ingredients
    )
    tags = [L.dietary_name(tag) for tag in meal.tags]
    return (
        '<div class="ga-meal"><div class="ga-meal-head"><div>'
        f'{C.badge(L.MEAL_TYPE_RU.get(meal_type, meal_type), "info", L.MEAL_TYPE_EMOJI.get(meal_type, ""))}'
        f'<div class="ga-meal-title">{C.e(meal.name)}</div>'
        "</div>"
        f'<div class="ga-meal-kcal"><b>{meal.kcal:.0f}</b><span>ккал</span></div>'
        "</div>"
        '<div class="ga-meal-macros">'
        + C.chips(
            [
                f"Б {meal.protein_g:.0f} г",
                f"Ж {meal.fat_g:.0f} г",
                f"У {meal.carbs_g:.0f} г",
                f"⏱ {meal.minutes} мин",
            ]
        )
        + "</div>"
        + (f'<div class="ga-meal-ing"><strong>Состав:</strong> {C.e(ingredients)}</div>' if ingredients else "")
        + (f'<div class="ga-meal-instr">👩‍🍳 {C.e(meal.instructions_short)}</div>' if meal.instructions_short else "")
        + (f'<div style="margin-top:10px">{C.chips(tags)}</div>' if tags else "")
        + "</div>"
    )


def _day_totals(day: DayMenu) -> dict[str, float]:
    if day.totals:
        return {
            "kcal": float(day.totals.get("kcal", 0.0)),
            "protein_g": float(day.totals.get("protein_g", 0.0)),
            "fat_g": float(day.totals.get("fat_g", 0.0)),
            "carbs_g": float(day.totals.get("carbs_g", 0.0)),
        }
    return {
        "kcal": sum(m.kcal for m in day.meals),
        "protein_g": sum(m.protein_g for m in day.meals),
        "fat_g": sum(m.fat_g for m in day.meals),
        "carbs_g": sum(m.carbs_g for m in day.meals),
    }


def _bars_card_html(plan: NutritionPlan, day: DayMenu, totals: dict[str, float]) -> str:
    targets = [
        ("Калории", "kcal", "ккал", plan.calories, "", 0.10),
        ("Белки", "protein_g", "г", plan.protein_g, "is-protein", 0.15),
        ("Жиры", "fat_g", "г", plan.fat_g, "is-fat", 0.15),
        ("Углеводы", "carbs_g", "г", plan.carbs_g, "is-carbs", 0.15),
    ]
    rows: list[dict[str, Any]] = []
    for label, key, unit, target, cls, tolerance in targets:
        value = float(totals.get(key, 0.0))
        pct = (value / target * 100.0) if target else 0.0
        over = pct > 100.0 * (1.0 + tolerance)
        rows.append(
            {
                "label": label,
                "value_text": f"{value:.0f} / {target:.0f} {unit}",
                "pct": min(pct, 100.0),
                "cls": f"is-{key}" if key in ("protein_g", "fat_g", "carbs_g") else "",
                "over": over or key == "kcal" and pct > 100.0 * (1.0 + tolerance),
            }
        )
    kcal_badge = C.badge(f"{totals['kcal']:.0f} ккал", "accent")
    target_badge = C.badge(f"цель {plan.calories:.0f} ккал", "outline")
    return (
        '<div class="ga-card">'
        f'<div class="ga-row-between"><div class="ga-card-title">КБЖУ дня · День {day.day_index}</div>'
        f'<div class="ga-row">{kcal_badge}{target_badge}</div></div>'
        f'<div style="margin-top:12px">{C.bars_html(rows)}</div>'
        '<div class="ga-small ga-muted" style="margin-top:10px">Допустимое отклонение от цели — около 10% по калориям '
        "и 15% по белку; прогресс-бары показывают, насколько меню дня закрывает цель.</div></div>"
    )


def _render_plan(plan: NutritionPlan, profile: UserProfile, services: Any, user_id: str) -> None:
    goal_ru = L.GOAL_RU.get(plan.goal, plan.goal)
    C.hero(
        f"Питание · {goal_ru}",
        "Цели КБЖУ рассчитаны под ваш профиль, меню собрано из блюд с учётом ограничений. "
        "Блюда можно менять на равные по калориям и белку, а цель — пересчитать в один клик.",
        eyebrow="Питание · план на неделю",
        chips=[
            f"{plan.calories:.0f} ккал/сутки",
            f"Б {plan.protein_g:.0f} г",
            f"Ж {plan.fat_g:.0f} г",
            f"У {plan.carbs_g:.0f} г",
            f"цель: {goal_ru}",
        ],
    )
    C.disclaimer(
        "Это общие рекомендации, а не медицинская диета. При хронических заболеваниях, беременности и "
        "кормлении грудью согласуйте рацион с врачом. Меню — шаблон, который можно менять под себя.",
        title="Дисклеймер по питанию",
    )
    error = st.session_state.get("nutrition_error")
    if error:
        if C.error_state(
            "Не удалось выполнить действие с питанием",
            f"{error}. Попробуйте ещё раз — профиль и текущее меню сохранены.",
            key="nutrition_retry",
        ):
            _generate(services, user_id)

    notice = st.session_state.pop("nutrition_notice", None)
    if notice:
        C.callout(notice, tone="success", icon="✅")

    calcs = None
    try:
        calcs = services.calc_profile_preview(profile)
    except Exception:
        calcs = None
    rate_hint = "поддержание веса"
    if calcs is not None:
        if calcs.weekly_rate_kg > 0:
            sign = "−" if profile.goal == "cut" else "+"
            rate_hint = f"{sign}{L.fmt_dec(calcs.weekly_rate_kg, 2)} кг/нед"
            if calcs.eta_weeks:
                rate_hint += f" · ≈ {L.fmt_dec(calcs.eta_weeks, 1)} нед"
        else:
            rate_hint = "без изменения массы"

    C.metrics(
        [
            {"label": "Цель, ккал", "value": f"{plan.calories:.0f}", "hint": rate_hint, "icon": "🎯", "tone": "accent"},
            {"label": "Белки", "value": f"{plan.protein_g:.0f} г", "hint": "в сутки", "icon": "🥚", "tone": "success"},
            {"label": "Жиры", "value": f"{plan.fat_g:.0f} г", "hint": "в сутки", "icon": "🥑", "tone": "warning"},
            {"label": "Углеводы", "value": f"{plan.carbs_g:.0f} г", "hint": "в сутки", "icon": "🍠", "tone": "accent"},
            {"label": "BMR", "value": f"{plan.bmr:.0f} ккал", "hint": "базовый обмен", "icon": "🔥"},
            {"label": "TDEE", "value": f"{plan.tdee:.0f} ккал", "hint": "суточный расход", "icon": "⚡"},
        ],
        cols=3,
    )

    limits = [L.dietary_name(x) for x in profile.dietary] + [
        f"без: {x}" for x in profile.disliked_products
    ]
    if limits:
        C.render(
            '<div class="ga-card is-tight"><div class="ga-row-between">'
            f'<div class="ga-kv-label">Учтённые ограничения профиля</div>{C.chips(limits)}</div></div>'
        )

    days = sorted(plan.days, key=lambda d: d.day_index)
    if not days:
        C.empty_state("Меню пока пустое", "В плане нет дней с блюдами. Попробуйте пересобрать план питания.", icon="🍽️")
        return

    options = [d.day_index for d in days]
    default_day = int(st.session_state.get("nutrition_day") or _default_day(plan))
    if default_day not in options:
        default_day = options[0]
    selected = st.segmented_control(
        "День меню",
        options=options,
        default=default_day,
        format_func=lambda d: f"День {d}",
        key="nutrition_day_control",
    )
    if selected is None:
        selected = default_day
    st.session_state["nutrition_day"] = int(selected)
    day = next((d for d in days if d.day_index == int(selected)), days[0])

    C.section_title(f"Меню · День {day.day_index}", kicker="Блюда и КБЖУ", count=len(day.meals))
    if not day.meals:
        C.empty_state(
            "На этот день меню пустое",
            "Под ограничения профиля не нашлось подходящих блюд. Ослабьте ограничения в профиле "
            "или пересоберите план питания.",
            icon="🍽️",
        )
        return
    totals = _day_totals(day)
    C.render(_bars_card_html(plan, day, totals))

    for idx, meal in enumerate(day.meals):
        C.render(_meal_card_html(meal))
        action_col, _sp = st.columns([1, 3])
        with action_col:
            if st.button(f"🔄 Заменить блюдо №{idx + 1}", key=f"swap|{day.day_index}|{idx}", use_container_width=True):
                _swap_meal(services, user_id, day.day_index, idx)

    if plan.citations:
        with st.expander(f"📚 Источники (база знаний) · {len(plan.citations)}"):
            st.markdown("\n".join(f"- **{L.kb_title(doc_id)}** · `{doc_id}`" for doc_id in plan.citations))

    if plan.notes:
        with st.expander("📝 Памятка и пояснения агента", expanded=False):
            st.markdown(plan.notes)

    C.section_title("Сменить цель", kicker="Пересчитать КБЖУ и меню")
    goal_options = ["cut", "maintain", "bulk"]
    current_index = goal_options.index(plan.goal) if plan.goal in goal_options else 0
    new_goal = st.selectbox(
        "Новая цель",
        options=goal_options,
        index=current_index,
        format_func=lambda x: f"{L.GOAL_EMOJI[x]} {L.GOAL_RU[x]} — {L.GOAL_DESC[x]}",
        key=f"nutrition_goal_{plan.goal}",
        help="Смена цели обновит профиль и пересоберёт меню на неделю.",
    )
    st.caption(
        "При смене цели меню будет собрано заново, а в разделе «Программа» появится предложение "
        "пересобрать тренировочный план."
    )
    if st.button("Сменить цель и пересобрать меню", type="primary", key="nutrition_change_goal"):
        if new_goal == plan.goal:
            C.callout("Цель уже выбрана — меню можно пересобрать кнопкой ниже.", tone="info")
        else:
            profile.goal = new_goal
            try:
                services.save_profile(profile)
            except Exception as exc:
                st.session_state["nutrition_error"] = f"Не удалось обновить профиль: {exc}"
                st.rerun()
            st.session_state["needs_replan"] = True
            st.session_state["program_notice"] = (
                "Цель в профиле изменилась — стоит пересобрать тренировочную программу под новую цель."
            )
            S.sync_session()
            _generate(services, user_id)

    if st.button("♻️ Пересобрать меню без смены цели", key="nutrition_regenerate"):
        _generate(services, user_id)


def render() -> None:
    S.init_session()
    profile = S.guard_profile(icon="🥗")
    if profile is None:
        return
    services = S.get_services()
    user_id = S.current_user_id()
    plan = services.get_nutrition_plan(user_id)
    if plan is None:
        C.hero(
            "Питание под вашу цель",
            "Соберём ориентиры по калориям и БЖУ, а затем — меню на 7 дней с учётом пищевых "
            "ограничений и нелюбимых продуктов. Блюда можно менять в один клик.",
            eyebrow="Питание · старт",
            chips=[L.GOAL_RU.get(profile.goal, profile.goal), "меню на 7 дней", "КБЖУ под цель"],
        )
        C.disclaimer(
            "Это общие рекомендации, а не медицинская диета. При хронических заболеваниях, беременности и "
            "кормлении грудью согласуйте рацион с врачом.",
            title="Дисклеймер по питанию",
        )
        error = st.session_state.get("nutrition_error")
        if error and C.error_state(
            "Не удалось составить план питания",
            f"{error}. Проверьте профиль и попробуйте ещё раз.",
            key="nutrition_retry_empty",
        ):
            _generate(services, user_id)
        C.empty_state(
            "План питания ещё не составлен",
            "Нажмите «Составить план питания» — агент рассчитает калории и БЖУ под цель и предложит "
            "меню на неделю из подходящих блюд.",
            icon="🥗",
        )
        if st.button("🥗 Составить план питания", type="primary", key="nutrition_generate"):
            _generate(services, user_id)
        return
    _render_plan(plan, profile, services, user_id)


if __name__ == "__main__":
    render()
