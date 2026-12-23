"""Онбординг-визард профиля (U-2): 5 шагов, валидация, превью КБЖУ и редактирование."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import streamlit as st

from gym_ai.schemas import UserProfile
from gym_ai.ui import components as C
from gym_ai.ui import labels as L
from gym_ai.ui import state as S

STEP_TITLES = ("О себе", "Цель и зал", "Здоровье и быт", "Питание", "Проверка")
INJURY_OPTIONS = [
    "боль в колене",
    "боль в пояснице",
    "боль в плече",
    "боль в локте",
    "боль в запястье",
    "боль в голеностопе",
    "грыжа / протрузия",
]
WIZARD_DEFAULTS: dict[str, Any] = {
    "ob_name": "",
    "ob_sex": "female",
    "ob_age": 28,
    "ob_height_cm": 168.0,
    "ob_weight_kg": 65.0,
    "ob_goal": "cut",
    "ob_experience": "beginner",
    "ob_days_per_week": 3,
    "ob_training_place": "gym",
    "ob_equipment": list(L.EQUIPMENT_GYM),
    "ob_injuries": [],
    "ob_injuries_custom": "",
    "ob_medical_notes": "",
    "ob_sleep_hours": 7.0,
    "ob_steps_per_day": 6000,
    "ob_activity_level": "light",
    "ob_dietary": [],
    "ob_disliked_products": "",
}


def _copy_defaults() -> dict[str, Any]:
    return {key: list(value) if isinstance(value, list) else value for key, value in WIZARD_DEFAULTS.items()}


def _profile_draft(profile: UserProfile) -> dict[str, Any]:
    return {
        "ob_name": profile.name or "",
        "ob_sex": profile.sex,
        "ob_age": int(profile.age),
        "ob_height_cm": float(profile.height_cm),
        "ob_weight_kg": float(profile.weight_kg),
        "ob_goal": profile.goal,
        "ob_experience": profile.experience,
        "ob_days_per_week": int(profile.days_per_week),
        "ob_training_place": profile.training_place,
        "ob_equipment": list(profile.equipment),
        "ob_injuries": list(profile.injuries),
        "ob_injuries_custom": "",
        "ob_medical_notes": "\n".join(profile.medical_notes),
        "ob_sleep_hours": float(profile.sleep_hours),
        "ob_steps_per_day": int(profile.steps_per_day),
        "ob_activity_level": profile.activity_level,
        "ob_dietary": list(profile.dietary),
        "ob_disliked_products": ", ".join(profile.disliked_products),
    }


def _reset_wizard_state() -> None:
    for key in list(st.session_state.keys()):
        if str(key).startswith("ob_"):
            del st.session_state[key]
    st.session_state["ob_step"] = 0
    st.session_state["ob_editing"] = False
    st.session_state["ob_draft"] = None


def _init_wizard_defaults(profile: UserProfile | None = None) -> None:
    draft = _copy_defaults() if profile is None else _profile_draft(profile)
    st.session_state["ob_draft"] = draft
    for key, value in draft.items():
        st.session_state[key] = list(value) if isinstance(value, list) else value


def _snapshot_widgets() -> dict[str, Any]:
    snapshot: dict[str, Any] = {}
    for key, default in WIZARD_DEFAULTS.items():
        value = st.session_state.get(key, default)
        snapshot[key] = list(value) if isinstance(value, list) else value
    return snapshot


def _apply_draft_values(draft: dict[str, Any]) -> None:
    """Восстанавливает значения шагов, которые Streamlit очистил как неотрисованные."""
    for key, default in WIZARD_DEFAULTS.items():
        if key not in st.session_state:
            value = draft.get(key, default)
            st.session_state[key] = list(value) if isinstance(value, list) else value


def _apply_equipment_preset_cb(place: str) -> None:
    st.session_state["ob_training_place"] = place
    st.session_state["ob_equipment"] = list(L.EQUIPMENT_GYM if place == "gym" else L.EQUIPMENT_HOME)


def _split_list(raw: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;\n]+", raw or "") if part.strip()]


def read_form() -> dict[str, Any]:
    injuries = list(st.session_state.get("ob_injuries", []))
    for item in _split_list(st.session_state.get("ob_injuries_custom", "")):
        if item not in injuries:
            injuries.append(item)
    notes = [part.strip() for part in re.split(r"[\n;]+", st.session_state.get("ob_medical_notes", "")) if part.strip()]
    dietary = list(st.session_state.get("ob_dietary", []))
    disliked = _split_list(st.session_state.get("ob_disliked_products", ""))
    return {
        "name": str(st.session_state.get("ob_name", "")).strip(),
        "sex": st.session_state.get("ob_sex", "female"),
        "age": int(st.session_state.get("ob_age", 28)),
        "height_cm": float(st.session_state.get("ob_height_cm", 168.0)),
        "weight_kg": float(st.session_state.get("ob_weight_kg", 65.0)),
        "goal": st.session_state.get("ob_goal", "cut"),
        "experience": st.session_state.get("ob_experience", "beginner"),
        "days_per_week": int(st.session_state.get("ob_days_per_week", 3)),
        "training_place": st.session_state.get("ob_training_place", "gym"),
        "equipment": list(st.session_state.get("ob_equipment", [])),
        "injuries": injuries,
        "medical_notes": notes,
        "dietary": dietary,
        "disliked_products": disliked,
        "sleep_hours": float(st.session_state.get("ob_sleep_hours", 7.0)),
        "steps_per_day": int(st.session_state.get("ob_steps_per_day", 6000)),
        "activity_level": st.session_state.get("ob_activity_level", "light"),
    }


def build_profile() -> UserProfile:
    data = read_form()
    return UserProfile(
        user_id=S.current_user_id(),
        updated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **data,
    )


def validate_step(step: int) -> list[str]:
    data = read_form()
    errors: list[str] = []
    if step == 0:
        if not (14 <= data["age"] <= 90):
            errors.append("Возраст должен быть от 14 до 90 лет.")
        if not (120 <= data["height_cm"] <= 230):
            errors.append("Рост должен быть от 120 до 230 см.")
        if not (35 <= data["weight_kg"] <= 300):
            errors.append("Вес должен быть от 35 до 300 кг.")
        if len(data["name"]) > 60:
            errors.append("Имя слишком длинное — до 60 символов.")
    elif step == 1:
        if data["goal"] not in L.GOAL_RU:
            errors.append("Выберите цель тренировок.")
        if data["experience"] not in L.EXPERIENCE_RU:
            errors.append("Выберите уровень опыта.")
        if not (2 <= data["days_per_week"] <= 6):
            errors.append("Количество тренировок в неделю — от 2 до 6.")
        if data["training_place"] not in L.PLACE_RU:
            errors.append("Укажите место тренировок.")
        if not data["equipment"]:
            errors.append("Выберите хотя бы один пункт оборудования (собственный вес тоже подходит).")
    elif step == 2:
        if not (4 <= data["sleep_hours"] <= 10):
            errors.append("Сон должен быть от 4 до 10 часов.")
        if not (0 <= data["steps_per_day"] <= 30000):
            errors.append("Шаги в день — от 0 до 30 000.")
        if data["activity_level"] not in L.ACTIVITY_RU:
            errors.append("Выберите уровень активности.")
    return errors


def _bmi_note(bmi: float) -> str:
    if bmi < 18.5:
        return "ниже нормы"
    if bmi < 25:
        return "норма"
    if bmi < 30:
        return "избыточный вес"
    return "ожирение"


def _preview_items(profile: UserProfile) -> tuple[list[dict[str, str]], list[str]]:
    calcs = S.get_services().calc_profile_preview(profile)
    rate = calcs.weekly_rate_kg
    if rate > 0:
        if profile.goal == "cut":
            rate_text = f"−{L.fmt_dec(rate, 2)} кг/нед"
        elif profile.goal == "bulk":
            rate_text = f"+{L.fmt_dec(rate, 2)} кг/нед"
        else:
            rate_text = f"{L.fmt_dec(rate, 2)} кг/нед"
    else:
        rate_text = "поддержание"
    eta_text = (
        f"≈ {L.fmt_dec(calcs.eta_weeks, 1)} нед до −5% массы"
        if calcs.eta_weeks
        else "без изменения массы"
    )
    items = [
        {"label": "ИМТ", "value": L.fmt_dec(calcs.bmi, 1), "hint": _bmi_note(calcs.bmi), "icon": "⚖️"},
        {"label": "BMR", "value": f"{calcs.bmr:.0f} ккал", "hint": "базовый обмен", "icon": "🔥"},
        {"label": "TDEE", "value": f"{calcs.tdee:.0f} ккал", "hint": "суточный расход", "icon": "⚡"},
        {
            "label": "Цель",
            "value": f"{calcs.target_kcal:.0f} ккал",
            "hint": L.GOAL_DESC.get(profile.goal, ""),
            "icon": "🎯",
            "tone": "accent",
        },
        {"label": "Белки", "value": f"{calcs.protein_g:.0f} г", "hint": "в сутки", "icon": "🥚", "tone": "success"},
        {"label": "Жиры", "value": f"{calcs.fat_g:.0f} г", "hint": "в сутки", "icon": "🥑", "tone": "warning"},
        {"label": "Углеводы", "value": f"{calcs.carbs_g:.0f} г", "hint": "в сутки", "icon": "🍠", "tone": "accent"},
        {"label": "Темп", "value": rate_text, "hint": eta_text, "icon": "📈"},
    ]
    return items, list(calcs.warnings)


def _render_profile_summary(profile: UserProfile) -> None:
    name = profile.name or "друг"
    C.hero(
        f"Привет, {name}!",
        "Это ваш профиль: на его основе агент собирает программу, питание и адаптирует нагрузку. "
        "Данные можно изменить в любой момент — программа и меню пересоберутся под новую цель.",
        eyebrow="Онбординг · профиль",
        chips=[
            L.GOAL_RU.get(profile.goal, profile.goal),
            L.EXPERIENCE_RU.get(profile.experience, profile.experience),
            f"{profile.days_per_week} дн/нед",
            L.PLACE_RU.get(profile.training_place, profile.training_place),
        ],
    )
    try:
        items, warnings = _preview_items(profile)
        C.section_title("Ваши ориентиры", kicker="Расчёт под цель")
        C.metrics(items, cols=4)
        for warning in warnings:
            C.callout(warning, title="Обратите внимание", tone="warning", icon="⚠️")
    except Exception as exc:  # pragma: no cover - защита от неожиданных ошибок расчёта
        C.callout(f"Не удалось рассчитать превью: {exc}", title="Расчёт недоступен", tone="warning")

    C.section_title("Данные профиля", kicker="Анкета")
    equipment = [L.equipment_name(x) for x in profile.equipment]
    injuries = list(profile.injuries) or ["нет"]
    notes = list(profile.medical_notes) or ["нет"]
    dietary = [L.dietary_name(x) for x in profile.dietary] or ["без ограничений"]
    disliked = list(profile.disliked_products) or ["нет"]
    kv = C.kv_grid_html(
        [
            ("Пол", C.e("Женский" if profile.sex == "female" else "Мужской")),
            ("Возраст", C.e(f"{profile.age} лет")),
            ("Рост", C.e(f"{profile.height_cm:g} см")),
            ("Вес", C.e(f"{profile.weight_kg:g} кг")),
            ("Цель", C.e(L.GOAL_RU.get(profile.goal, profile.goal))),
            ("Опыт", C.e(L.EXPERIENCE_RU.get(profile.experience, profile.experience))),
            ("Тренировок в неделю", C.e(f"{profile.days_per_week}")),
            ("Место", C.e(L.PLACE_RU.get(profile.training_place, profile.training_place))),
            ("Сон", C.e(f"{profile.sleep_hours:g} ч")),
            ("Шаги в день", C.e(f"{profile.steps_per_day}")),
            ("Активность", C.e(L.ACTIVITY_RU.get(profile.activity_level, profile.activity_level))),
            ("Обновлён", C.e(L.format_date(profile.updated_at))),
        ]
    )
    C.render(
        '<div class="ga-card"><div class="ga-card-title">Анкета</div>'
        f'<div style="margin-top:12px">{kv}</div>'
        '<hr class="ga-divider" style="margin:14px 0">'
        f'<div class="ga-kv-item" style="margin-bottom:10px"><div class="ga-kv-label">Оборудование</div>'
        f'<div class="ga-kv-value">{C.chips(equipment)}</div></div>'
        '<div class="ga-kv">'
        f'<div class="ga-kv-item"><div class="ga-kv-label">Травмы и ограничения</div><div class="ga-kv-value">{C.chips(injuries)}</div></div>'
        f'<div class="ga-kv-item"><div class="ga-kv-label">Медицинские заметки</div><div class="ga-kv-value">{C.chips(notes)}</div></div>'
        f'<div class="ga-kv-item"><div class="ga-kv-label">Питание</div><div class="ga-kv-value">{C.chips(dietary)}</div></div>'
        f'<div class="ga-kv-item"><div class="ga-kv-label">Нелюбимые продукты</div><div class="ga-kv-value">{C.chips(disliked)}</div></div>'
        "</div></div>"
    )
    plan = S.get_active_plan()
    col1, col2 = st.columns([1, 1.4])
    with col1:
        if st.button("✏️ Редактировать профиль", type="primary", key="profile_edit"):
            st.session_state["ob_step"] = 0
            st.session_state["ob_editing"] = True
            _init_wizard_defaults(profile)
            st.rerun()
    with col2:
        if plan is None and st.button("Составить программу →", key="profile_to_program"):
            S.go("program")
        elif plan is not None and st.button("К тренировке →", key="profile_to_workout"):
            S.go("workout")

    C.disclaimer(
        "gym-ai — образовательный сервис и не заменяет врача. При хронических заболеваниях, "
        "беременности, боли или травмах согласуйте программу и рацион со специалистом.",
        title="Дисклеймер",
    )


def _render_step(step: int) -> None:
    if step == 0:
        st.markdown("#### Шаг 1 · Расскажите о себе")
        col1, col2 = st.columns(2)
        with col1:
            st.text_input("Имя (необязательно)", key="ob_name", placeholder="Например, Анна", help="Так агент будет обращаться в чате и подсказках.")
            st.radio(
                "Пол",
                options=["female", "male"],
                format_func=lambda x: "Женский" if x == "female" else "Мужской",
                horizontal=True,
                key="ob_sex",
                help="Нужен для формулы BMR (Миффлина — Сан Жеора).",
            )
            st.number_input("Возраст, лет", min_value=14, max_value=90, step=1, key="ob_age", help="Допустимо от 14 до 90 лет.")
        with col2:
            st.number_input("Рост, см", min_value=120.0, max_value=230.0, step=1.0, format="%.0f", key="ob_height_cm", help="От 120 до 230 см.")
            st.number_input("Вес, кг", min_value=35.0, max_value=300.0, step=0.5, format="%.1f", key="ob_weight_kg", help="От 35 до 300 кг.")
            st.caption("Шаг 1 из 5 · эти данные нужны для расчёта калорий и безопасной нагрузки.")
    elif step == 1:
        st.markdown("#### Шаг 2 · Цель, опыт и место тренировок")
        st.radio(
            "Цель",
            options=["cut", "maintain", "bulk"],
            format_func=lambda x: f"{L.GOAL_EMOJI[x]} {L.GOAL_RU[x]} — {L.GOAL_DESC[x]}",
            key="ob_goal",
        )
        col1, col2 = st.columns(2)
        with col1:
            st.selectbox(
                "Опыт тренировок",
                options=["beginner", "intermediate", "advanced"],
                format_func=lambda x: L.EXPERIENCE_RU[x],
                key="ob_experience",
                help="Влияет на объём, сложность упражнений и запас повторов (RIR).",
            )
        with col2:
            st.slider("Тренировок в неделю", min_value=2, max_value=6, step=1, key="ob_days_per_week", help="От 2 до 6 дней.")
        st.radio(
            "Где тренируетесь",
            options=["gym", "home"],
            format_func=lambda x: "🏋️ Зал" if x == "gym" else "🏠 Дом",
            horizontal=True,
            key="ob_training_place",
        )
        st.markdown("**Доступное оборудование**")
        preset_col1, preset_col2, _sp = st.columns([1, 1, 1.2])
        with preset_col1:
            st.button(
                "Пресет: зал",
                key="ob_preset_gym",
                on_click=_apply_equipment_preset_cb,
                args=("gym",),
                help="Зал: штанга, гантели, тренажёры, блок, гиря, резинки, турник, скамья, свой вес.",
            )
        with preset_col2:
            st.button(
                "Пресет: дом",
                key="ob_preset_home",
                on_click=_apply_equipment_preset_cb,
                args=("home",),
                help="Дом: гантели, резинки, турник и собственный вес.",
            )
        all_equipment = list(L.EQUIPMENT_GYM)
        current_equipment = list(st.session_state.get("ob_equipment", []))
        for item in current_equipment:
            if item not in all_equipment:
                all_equipment.append(item)
        st.multiselect(
            "Оборудование",
            options=all_equipment,
            format_func=L.equipment_name,
            key="ob_equipment",
            placeholder="Выберите оборудование",
            help="Собственный вес доступен всегда — упражнения с ним можно выполнять даже без инвентаря.",
        )
        st.caption("Шаг 2 из 5 · по этому списку агент отбирает только доступные упражнения.")
    elif step == 2:
        st.markdown("#### Шаг 3 · Здоровье, восстановление и активность")
        existing_injuries = [x for x in st.session_state.get("ob_injuries", []) if x not in INJURY_OPTIONS]
        injury_options = INJURY_OPTIONS + existing_injuries
        st.multiselect(
            "Травмы и ограничения",
            options=injury_options,
            key="ob_injuries",
            placeholder="Нет травм — оставьте пустым или выберите из списка",
            help="Отметьте зоны, которые болят или беспокоят: упражнения с нагрузкой на них будут исключены.",
        )
        st.text_input(
            "Другое по травмам (через запятую)",
            key="ob_injuries_custom",
            placeholder="например: боль в колене после бега",
            help="Свободное описание добавится к списку травм.",
        )
        st.text_area(
            "Медицинские заметки",
            key="ob_medical_notes",
            height=80,
            placeholder="например: гипертония\nаллергия на орехи",
            help="Каждая заметка с новой строки. Это не диагноз, а повод проявить осторожность и предупредить пользователя.",
        )
        col1, col2 = st.columns(2)
        with col1:
            st.slider(
                "Сон, часов в сутки",
                min_value=4.0,
                max_value=10.0,
                step=0.5,
                format="%.1f",
                key="ob_sleep_hours",
                help="От 4 до 10 часов. Меньше 6 часов — риск перетренированности.",
            )
            st.number_input("Шаги в день", min_value=0, max_value=30000, step=500, key="ob_steps_per_day", help="От 0 до 30 000 шагов.")
        with col2:
            st.selectbox(
                "Уровень активности",
                options=["sedentary", "light", "moderate", "high"],
                format_func=lambda x: L.ACTIVITY_RU[x],
                key="ob_activity_level",
                help="Используется для расчёта TDEE вместе с шагами.",
            )
        st.caption("Шаг 3 из 5 · при травмах и заметках агент исключит рискованные упражнения и покажет предупреждения.")
    elif step == 3:
        st.markdown("#### Шаг 4 · Питание")
        st.multiselect(
            "Пищевые ограничения",
            options=list(L.DIETARY_OPTIONS),
            format_func=L.dietary_name,
            key="ob_dietary",
            placeholder="Ограничений нет — оставьте пустым",
            help="В меню попадут только блюда, подходящие под отмеченные ограничения.",
        )
        st.text_input(
            "Нелюбимые продукты (через запятую)",
            key="ob_disliked_products",
            placeholder="например: творог, рыба",
            help="Блюда с этими продуктами будут исключены из меню.",
        )
        st.caption("Шаг 4 из 5 · ограничения видны в разделе «Питание» и учитываются при замене блюд.")
    else:
        st.markdown("#### Шаг 5 · Проверка данных")
        profile = build_profile()
        data = read_form()
        equipment = [L.equipment_name(x) for x in data["equipment"]]
        injuries = data["injuries"] or ["нет"]
        dietary = [L.dietary_name(x) for x in data["dietary"]] or ["без ограничений"]
        kv = C.kv_grid_html(
            [
                ("Имя", C.e(data["name"] or "—")),
                ("Пол", C.e("Женский" if data["sex"] == "female" else "Мужской")),
                ("Возраст", C.e(f"{data['age']} лет")),
                ("Рост / вес", C.e(f"{data['height_cm']:g} см · {data['weight_kg']:g} кг")),
                ("Цель", C.e(L.GOAL_RU.get(data["goal"], data["goal"]))),
                ("Опыт", C.e(L.EXPERIENCE_RU.get(data["experience"], data["experience"]))),
                ("Тренировок в неделю", C.e(f"{data['days_per_week']}")),
                ("Место", C.e(L.PLACE_RU.get(data["training_place"], data["training_place"]))),
                ("Сон / шаги", C.e(f"{data['sleep_hours']:g} ч · {data['steps_per_day']} шагов")),
                ("Активность", C.e(L.ACTIVITY_RU.get(data["activity_level"], data["activity_level"]))),
            ]
        )
        C.render(
            '<div class="ga-card"><div class="ga-card-title">Сводка анкеты</div>'
            f'<div style="margin-top:12px">{kv}</div><hr class="ga-divider" style="margin:14px 0">'
            f'<div class="ga-kv-item" style="margin-bottom:10px"><div class="ga-kv-label">Оборудование</div>'
            f'<div class="ga-kv-value">{C.chips(equipment)}</div></div>'
            '<div class="ga-kv">'
            f'<div class="ga-kv-item"><div class="ga-kv-label">Травмы и ограничения</div><div class="ga-kv-value">{C.chips(injuries)}</div></div>'
            f'<div class="ga-kv-item"><div class="ga-kv-label">Питание</div><div class="ga-kv-value">{C.chips(dietary)}</div></div>'
            "</div></div>"
        )
        try:
            items, warnings = _preview_items(profile)
            C.section_title("Предварительный расчёт", kicker="КБЖУ и темп")
            C.metrics(items, cols=4)
            if warnings:
                C.render(
                    C.stack(
                        C.callout_html(w, title="Обратите внимание", tone="warning", icon="⚠️")
                        for w in warnings
                    )
                )
        except Exception as exc:
            C.callout(f"Не удалось рассчитать превью: {exc}", title="Расчёт недоступен", tone="warning")
        st.caption("Шаг 5 из 5 · проверьте данные и сохраните профиль — после этого откроется подбор программы.")


def _render_wizard(existing_profile: UserProfile | None) -> None:
    if "ob_step" not in st.session_state:
        st.session_state["ob_step"] = 0
    step = int(st.session_state.get("ob_step", 0))
    step = max(0, min(len(STEP_TITLES) - 1, step))
    draft = st.session_state.get("ob_draft")
    if not isinstance(draft, dict):
        _init_wizard_defaults(existing_profile if st.session_state.get("ob_editing") else None)
        draft = st.session_state["ob_draft"]
    _apply_draft_values(draft)

    if st.session_state.get("ob_editing") and existing_profile is not None:
        C.hero(
            "Редактирование профиля",
            "Меняйте только то, что нужно: после сохранения активный план и история сохранятся. "
            "Если изменится цель или число тренировок — предложим пересобрать программу.",
            eyebrow="Онбординг · редактирование",
            chips=[f"Шаг {step + 1} из {len(STEP_TITLES)}", STEP_TITLES[step]],
        )
    else:
        C.hero(
            "Давайте познакомимся",
            "Пять коротких шагов — и агент подберёт недельную программу, питание и будет "
            "адаптировать нагрузку по вашим отзывам после тренировок.",
            eyebrow="Онбординг · 5 шагов",
            chips=[f"Шаг {step + 1} из {len(STEP_TITLES)}", STEP_TITLES[step], "≈ 2 минуты"],
        )
    C.render(C.steps_html(STEP_TITLES, step))
    st.progress((step + 1) / len(STEP_TITLES))

    errors = st.session_state.pop("ob_errors", [])
    for err in errors:
        C.callout(err, title="Проверьте данные", tone="danger", icon="⚠️")

    _render_step(step)

    st.markdown("")
    nav_cols = st.columns([1, 1, 1, 1.4])
    with nav_cols[0]:
        if step > 0 and st.button("← Назад", key="ob_back"):
            st.session_state["ob_draft"] = _snapshot_widgets()
            st.session_state["ob_step"] = step - 1
            st.rerun()
    with nav_cols[1]:
        if st.session_state.get("ob_editing"):
            if st.button("Отмена", key="ob_cancel"):
                _reset_wizard_state()
                st.rerun()
        elif step == 0 and (existing_profile is not None or S.get_profile() is not None):
            if st.button("Отмена", key="ob_cancel"):
                _reset_wizard_state()
                st.rerun()
    with nav_cols[3]:
        is_last = step == len(STEP_TITLES) - 1
        label = "💾 Сохранить профиль" if is_last else "Далее →"
        if st.button(label, type="primary", key="ob_next", use_container_width=True):
            step_errors = validate_step(step)
            if step_errors:
                st.session_state["ob_errors"] = step_errors
                st.rerun()
            if not is_last:
                st.session_state["ob_draft"] = _snapshot_widgets()
                st.session_state["ob_step"] = step + 1
                st.rerun()
            profile = build_profile()
            services = S.get_services()
            old_profile = services.get_profile(profile.user_id)
            try:
                services.save_profile(profile)
            except Exception as exc:  # pragma: no cover
                st.session_state["ob_errors"] = [f"Не удалось сохранить профиль: {exc}"]
                st.rerun()
            replan_fields = ("goal", "days_per_week", "training_place", "experience")
            changed = old_profile is not None and any(
                getattr(old_profile, field) != getattr(profile, field) for field in replan_fields
            )
            if changed and S.get_active_plan() is not None:
                st.session_state["needs_replan"] = True
                st.session_state["program_notice"] = (
                    "Профиль изменился (цель, дни, место или опыт). Активный план сохранён — "
                    "можно пересобрать программу под новые параметры."
                )
            S.sync_session()
            _reset_wizard_state()
            st.toast("Профиль сохранён", icon="✅")
            S.go("program")


def render() -> None:
    S.init_session()
    profile = S.get_profile()
    if profile is not None and not st.session_state.get("ob_editing"):
        _render_profile_summary(profile)
        return
    _render_wizard(profile)


if __name__ == "__main__":
    render()
