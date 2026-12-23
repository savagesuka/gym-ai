"""Экран выбора недельной программы (U-3): генерация 3 вариантов, сравнение, активный план."""

from __future__ import annotations

from typing import Any

import streamlit as st

from gym_ai.schemas import UserProfile, WeekPlan
from gym_ai.ui import components as C
from gym_ai.ui import labels as L
from gym_ai.ui import state as S


def _plan_stats(plan: WeekPlan) -> dict[str, Any]:
    day_count = len(plan.days)
    exercises = [pe for day in plan.days for pe in day.exercises]
    total_sets = sum(pe.sets for pe in exercises)
    rirs = sorted({pe.rir for pe in exercises if pe.rir is not None})
    avg_minutes = round(sum(d.estimated_minutes for d in plan.days) / day_count) if day_count else 0
    per_day = [len(d.exercises) for d in plan.days]
    return {
        "days": day_count,
        "exercises": len(exercises),
        "sets": total_sets,
        "rir": ", ".join(str(r) for r in rirs) if rirs else "—",
        "minutes": avg_minutes,
        "per_day_min": min(per_day) if per_day else 0,
        "per_day_max": max(per_day) if per_day else 0,
    }


def _citations_expander(citations: list[str], label: str = "Источники (база знаний)") -> None:
    if not citations:
        return
    with st.expander(f"📚 {label} · {len(citations)}"):
        rows = [f"- **{L.kb_title(doc_id)}** · `{doc_id}`" for doc_id in citations]
        st.markdown("\n".join(rows))


def _generate_options(services: Any, user_id: str) -> None:
    try:
        with C.loading_block("Агент подбирает упражнения…"):
            plans = services.generate_plan_options(user_id)
        if not plans:
            raise RuntimeError("планировщик вернул пустой список вариантов")
        st.session_state["plan_options"] = plans
        st.session_state["program_error"] = None
        st.rerun()
    except Exception as exc:
        st.session_state["program_error"] = str(exc)
        st.rerun()


def _choose_plan(services: Any, user_id: str, plan: WeekPlan) -> None:
    try:
        services.set_active_plan(user_id, plan.plan_id)
    except Exception as exc:
        st.session_state["program_error"] = str(exc)
        st.rerun()
        return
    st.session_state["plan_options"] = None
    st.session_state["needs_replan"] = False
    st.session_state["program_notice"] = None
    st.session_state["program_error"] = None
    S.invalidate_data_cache()
    S.sync_session()
    st.toast(f"Программа «{L.VARIANT_RU.get(plan.variant, plan.variant)}» выбрана", icon="✅")
    S.go("workout")


def _render_error() -> None:
    error = st.session_state.get("program_error")
    if not error:
        return
    services = S.get_services()
    if C.error_state(
        "Не удалось собрать программу",
        f"{error}. Проверьте профиль и попробуйте ещё раз — данные не потеряны.",
        key="program_retry",
    ):
        _generate_options(services, S.current_user_id())


def _day_preview_rows(plan: WeekPlan) -> list[list[str]]:
    rows: list[list[str]] = []
    for day in plan.days:
        for idx, pe in enumerate(day.exercises, start=1):
            reps = f"{pe.rep_min}–{pe.rep_max}" if pe.rep_min != pe.rep_max else str(pe.rep_min)
            rows.append(
                [
                    f'<span class="ga-muted">Д{day.day_index}</span> · {C.e(pe.name_ru)}',
                    C.e(f"{pe.sets} × {reps}"),
                    C.e(L.format_rest(pe.rest_sec)),
                    C.e(str(pe.rir) if pe.rir is not None else "—"),
                    C.e(L.format_weight(pe.target_weight_kg)),
                ]
            )
    return rows


def _render_options(services: Any, user_id: str, options: list[WeekPlan], active: WeekPlan | None) -> None:
    C.hero(
        "Три варианта недели",
        "Выберите, как стартовать: объём и запас повторов отличаются, упражнения подобраны под "
        "ваш профиль. Активный план можно пересобрать в любой момент — история прогресса сохранится.",
        eyebrow="Программа · выбор варианта",
        chips=["3 варианта", f"{options[0].days_per_week} дн/нед", L.GOAL_RU.get(options[0].goal, "")],
    )
    _render_error()

    headers = ["Вариант", "Сплит", "Дней", "Упражнений/день", "Подходов/нед", "RIR", "≈ мин/тренировка"]
    rows: list[list[str]] = []
    for plan in options:
        st_info = _plan_stats(plan)
        per_day = (
            f"{st_info['per_day_min']}"
            if st_info["per_day_min"] == st_info["per_day_max"]
            else f"{st_info['per_day_min']}–{st_info['per_day_max']}"
        )
        rows.append(
            [
                C.badge(L.VARIANT_RU.get(plan.variant, plan.variant), "accent", L.VARIANT_EMOJI.get(plan.variant, "")),
                C.e(L.split_title(plan.split_name)),
                C.e(str(st_info["days"])),
                C.e(per_day),
                C.e(str(st_info["sets"])),
                C.e(st_info["rir"]),
                C.e(str(st_info["minutes"])),
            ]
        )
    C.section_title("Сравнение вариантов", kicker="Коротко о главном")
    C.render(C.table_html(headers, rows, numeric_cols=(2, 3, 4, 5, 6)))

    tabs = st.tabs(
        [f"{L.VARIANT_EMOJI.get(p.variant, '')} {L.VARIANT_RU.get(p.variant, p.variant)}" for p in options]
    )
    for tab, plan in zip(tabs, options):
        with tab:
            info = _plan_stats(plan)
            is_current = active is not None and active.plan_id == plan.plan_id
            sub = L.VARIANT_DESC.get(plan.variant, "")
            C.render(
                '<div class="ga-card is-soft"><div class="ga-row-between">'
                f'<div><div class="ga-card-title">{C.e(L.VARIANT_RU.get(plan.variant, plan.variant))}'
                f' {"· текущий план" if is_current else ""}</div>'
                f'<div class="ga-card-sub">{C.e(sub)}</div></div>'
                f'<div class="ga-row">{C.badge(L.split_title(plan.split_name), "outline")}'
                f'{C.badge(str(info["days"]) + " дн/нед", "info")}</div>'
                "</div>"
                f'<p class="ga-small" style="margin:10px 0 0">{C.e(plan.summary)}</p></div>'
            )
            if plan.rationale:
                C.callout(plan.rationale, title="Почему так", tone="accent", icon="🧠")
            C.section_title(f"Дни · {L.split_title(plan.split_name)}", kicker="Превью тренировок", count=len(plan.days))
            C.render(
                C.table_html(
                    ["Упражнение", "Подходы × повторы", "Отдых", "RIR", "Вес"],
                    _day_preview_rows(plan),
                    numeric_cols=(1, 2, 3, 4),
                )
            )
            _citations_expander(plan.citations)
            if is_current:
                st.button(
                    "✓ Это текущий активный план",
                    key=f"current_{plan.plan_id}",
                    disabled=True,
                    use_container_width=False,
                )
            else:
                label = "Выбрать вариант →" if active is None else "Заменить план на этот →"
                if st.button(label, type="primary", key=f"choose_{plan.plan_id}"):
                    _choose_plan(services, user_id, plan)

    if active is not None:
        if st.button("← Вернуться к текущему плану", key="program_back_active"):
            st.session_state["plan_options"] = None
            st.session_state["program_error"] = None
            st.rerun()


def _render_active(plan: WeekPlan, profile: UserProfile, services: Any, user_id: str) -> None:
    info = _plan_stats(plan)
    focus: list[str] = []
    for day in plan.days:
        for muscle in day.focus_muscles:
            name = L.muscle_name(muscle)
            if name and name not in focus:
                focus.append(name)
    C.hero(
        f"Ваш план: {L.VARIANT_RU.get(plan.variant, plan.variant)}",
        plan.summary
        or "Недельная программа под вашу цель. Ниже — каждый день с упражнениями, техникой и подсказками.",
        eyebrow="Программа · активный план",
        chips=[
            L.split_title(plan.split_name),
            f"{info['days']} дн/нед",
            L.GOAL_RU.get(plan.goal, plan.goal),
            f"≈ {info['minutes']} мин",
        ],
    )
    _render_error()

    notice = st.session_state.get("program_notice")
    if notice:
        C.callout(notice, title="Профиль обновился", tone="warning", icon="🔔")
        if st.button("Скрыть уведомление", key="program_dismiss_notice"):
            st.session_state["program_notice"] = None
            st.session_state["needs_replan"] = False
            st.rerun()

    C.metrics(
        [
            {"label": "Дней в неделе", "value": str(info["days"]), "hint": L.split_title(plan.split_name), "icon": "📅"},
            {"label": "Упражнений", "value": str(info["exercises"]), "hint": "всего за неделю", "icon": "🏋️"},
            {"label": "Подходов", "value": str(info["sets"]), "hint": "всего за неделю", "icon": "🔢", "tone": "accent"},
            {"label": "RIR", "value": info["rir"], "hint": "запас повторов", "icon": "🎯", "tone": "success"},
        ]
    )

    if plan.rationale:
        C.callout(plan.rationale, title="Почему такой план", tone="accent", icon="🧠")
    if focus:
        C.render(f'<div class="ga-card is-tight"><div class="ga-kv-label">Фокус недели</div>{C.chips(focus)}</div>')
    _citations_expander(plan.citations)

    tabs = st.tabs([f"День {day.day_index} · {day.title}" for day in plan.days])
    for tab, day in zip(tabs, plan.days):
        with tab:
            focus_names = L.muscle_names(day.focus_muscles)
            C.render(
                '<div class="ga-row-between">'
                f'<div class="ga-row">{C.chips(focus_names)}</div>'
                f'<div class="ga-row">{C.badge(f"{len(day.exercises)} упражнений", "info")}'
                f'{C.badge(f"≈ {day.estimated_minutes} мин", "outline")}</div>'
                "</div>"
            )
            C.exercise_cards(day.exercises)

    C.section_title("Действия", kicker="Что дальше")
    col1, col2 = st.columns([1, 1.6])
    with col1:
        if st.button("💪 К тренировке →", type="primary", key="program_to_workout"):
            S.go("workout")
    with col2:
        if st.button("🔁 Пересобрать программу", key="program_regenerate"):
            _generate_options(services, user_id)
    st.caption(
        "Пересборка не удаляет текущий план: новые варианты появятся выше, а активный план сменится "
        "только после вашего выбора. История тренировок и прогресс сохраняются."
    )


def render() -> None:
    S.init_session()
    profile = S.guard_profile(icon="🗓️")
    if profile is None:
        return
    services = S.get_services()
    user_id = S.current_user_id()
    active = services.get_active_plan(user_id)
    options = st.session_state.get("plan_options")

    if options:
        _render_options(services, user_id, options, active)
        return
    if active is None:
        C.hero(
            "Соберём вашу неделю",
            "Агент подберёт упражнения под цель, опыт, оборудование и ограничения и предложит "
            "3 варианта — от щадящего до интенсивного. Каждое решение объясняется.",
            eyebrow="Программа · старт",
            chips=[L.GOAL_RU.get(profile.goal, profile.goal), f"{profile.days_per_week} дн/нед", L.PLACE_RU.get(profile.training_place, "")],
        )
        _render_error()
        C.empty_state(
            "Программа пока не составлена",
            "Нажмите «Составить программу» — это займёт несколько секунд. Если что-то пойдёт не так, "
            "данные профиля останутся на месте и можно повторить.",
            icon="🗓️",
        )
        if st.button("✨ Составить программу", type="primary", key="program_generate"):
            _generate_options(services, user_id)
        return
    _render_active(active, profile, services, user_id)


if __name__ == "__main__":
    render()
