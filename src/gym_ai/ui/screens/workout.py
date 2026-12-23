"""Экран тренировки (U-4): «Сегодня», логирование подходов, экран адаптации и история."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import uuid4

import streamlit as st

from gym_ai.schemas import (
    AdaptationResult,
    ExerciseLog,
    PlanExercise,
    Readiness,
    SetLog,
    UserProfile,
    WeekPlan,
    WorkoutDay,
    WorkoutLog,
)
from gym_ai.ui import components as C
from gym_ai.ui import labels as L
from gym_ai.ui import state as S

RPE_OPTIONS = ["—", "6", "6.5", "7", "7.5", "8", "8.5", "9", "9.5", "10"]
SET_FIELDS = ("weight", "reps", "rpe", "done")
READINESS_KEYS = {
    "wk_sleep": 3,
    "wk_soreness": 3,
    "wk_energy": 3,
    "wk_stress": 3,
}


def _row_key(eid: str, idx: int, field: str) -> str:
    return f"w|{eid}|{idx}|{field}"


def _default_row(pe: PlanExercise) -> dict[str, Any]:
    return {
        "weight": float(pe.target_weight_kg) if pe.target_weight_kg is not None else 0.0,
        "reps": int(pe.target_reps) if pe.target_reps is not None else int(pe.rep_max),
        "rpe": "—",
        "done": True,
    }


def _add_row_cb(eid: str, pe: PlanExercise) -> None:
    rows = int(st.session_state["workout_rows"].get(eid, pe.sets))
    prev = rows - 1
    defaults = _default_row(pe)
    if prev >= 0:
        for field in ("weight", "reps", "rpe"):
            value = st.session_state.get(_row_key(eid, prev, field))
            if value is not None:
                defaults[field] = value
    st.session_state[_row_key(eid, rows, "weight")] = float(defaults["weight"])
    st.session_state[_row_key(eid, rows, "reps")] = int(defaults["reps"])
    st.session_state[_row_key(eid, rows, "rpe")] = str(defaults["rpe"])
    st.session_state[_row_key(eid, rows, "done")] = True
    st.session_state["workout_rows"][eid] = rows + 1


def _delete_row_cb(eid: str, idx: int, rows: int) -> None:
    for j in range(idx + 1, rows):
        for field in SET_FIELDS:
            st.session_state[_row_key(eid, j - 1, field)] = st.session_state.get(_row_key(eid, j, field))
    for field in SET_FIELDS:
        st.session_state.pop(_row_key(eid, rows - 1, field), None)
    st.session_state["workout_rows"][eid] = max(1, rows - 1)


def _ensure_exercise_state(pe: PlanExercise) -> int:
    eid = pe.exercise_id
    rows_map = st.session_state["workout_rows"]
    if eid not in rows_map:
        rows_map[eid] = max(1, int(pe.sets))
        defaults = _default_row(pe)
        for idx in range(rows_map[eid]):
            for field, value in defaults.items():
                st.session_state.setdefault(_row_key(eid, idx, field), value)
        st.session_state.setdefault(f"w|{eid}|pain", False)
        st.session_state.setdefault(f"w|{eid}|pain_loc", L.PAIN_LOCATIONS[0])
        st.session_state.setdefault(f"w|{eid}|note", "")
    return int(rows_map[eid])


def _render_exercise_logger(pe: PlanExercise, index: int) -> None:
    eid = pe.exercise_id
    rows = _ensure_exercise_state(pe)
    label = f"{index}. {pe.name_ru} · {pe.sets}×{pe.rep_min}–{pe.rep_max}"
    with st.expander(label, expanded=True):
        C.render(
            '<div class="ga-exercise-meta">'
            + C.chips(
                [
                    f"Цель: {pe.sets} × {pe.rep_min}–{pe.rep_max} повт.",
                    f"Вес: {L.format_weight(pe.target_weight_kg)}",
                    f"Отдых {L.format_rest(pe.rest_sec)}",
                    *([f"RIR {pe.rir}"] if pe.rir is not None else []),
                    *([f"Цель: {pe.target_reps} повт."] if pe.target_reps is not None else []),
                ]
            )
            + C.exercise_details_html(pe)
            + "</div>"
        )
        if pe.note:
            st.caption(f"💡 {pe.note}")

        header_cols = st.columns([0.6, 1.4, 1.3, 1.2, 1.1, 0.6])
        for col, text in zip(header_cols, ("Подход", "Вес, кг", "Повторы", "RPE", "Выполнен", "")):
            col.markdown(f'<div class="ga-kv-label">{text}</div>', unsafe_allow_html=True)

        for idx in range(rows):
            cols = st.columns([0.6, 1.4, 1.3, 1.2, 1.1, 0.6])
            cols[0].markdown(f"**{idx + 1}**")
            cols[1].number_input(
                "Вес, кг",
                min_value=0.0,
                max_value=600.0,
                step=0.5,
                format="%.1f",
                key=_row_key(eid, idx, "weight"),
                label_visibility="collapsed",
            )
            cols[2].number_input(
                "Повторы",
                min_value=0,
                max_value=100,
                step=1,
                key=_row_key(eid, idx, "reps"),
                label_visibility="collapsed",
            )
            cols[3].selectbox(
                "RPE",
                options=RPE_OPTIONS,
                key=_row_key(eid, idx, "rpe"),
                label_visibility="collapsed",
            )
            cols[4].checkbox("Выполнен", key=_row_key(eid, idx, "done"), label_visibility="collapsed")
            if rows > 1:
                cols[5].button(
                    "✕",
                    key=f"del|{eid}|{idx}",
                    help="Удалить подход",
                    on_click=_delete_row_cb,
                    args=(eid, idx, rows),
                )
            else:
                cols[5].markdown("")

        add_col, _spacer = st.columns([1, 2.4])
        add_col.button("＋ Добавить подход", key=f"add|{eid}", on_click=_add_row_cb, args=(eid, pe))

        pain_cols = st.columns([1.05, 1.35, 2.6])
        pain_cols[0].checkbox("Была боль", key=f"w|{eid}|pain")
        if st.session_state.get(f"w|{eid}|pain"):
            st.session_state.setdefault(f"w|{eid}|pain_loc", L.PAIN_LOCATIONS[0])
            pain_cols[1].selectbox(
                "Где болит",
                options=L.PAIN_LOCATIONS,
                key=f"w|{eid}|pain_loc",
                label_visibility="collapsed",
            )
        pain_cols[2].text_input(
            "Заметка по упражнению",
            key=f"w|{eid}|note",
            placeholder="Заметка: например, тяжело шёл последний подход",
            label_visibility="collapsed",
        )


def _build_log(
    user_id: str,
    plan: WeekPlan,
    day: WorkoutDay,
    profile: UserProfile,
) -> tuple[WorkoutLog, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    entries: list[ExerciseLog] = []
    weight_limit = 2.0 * float(profile.weight_kg)
    rows_map = st.session_state.get("workout_rows", {})

    for pe in day.exercises:
        eid = pe.exercise_id
        rows = int(rows_map.get(eid, 0))
        sets: list[SetLog] = []
        for idx in range(rows):
            done = bool(st.session_state.get(_row_key(eid, idx, "done"), False))
            weight = float(st.session_state.get(_row_key(eid, idx, "weight"), 0.0) or 0.0)
            reps = int(st.session_state.get(_row_key(eid, idx, "reps"), 0) or 0)
            rpe_raw = st.session_state.get(_row_key(eid, idx, "rpe"), "—")
            rpe = None if rpe_raw in ("—", "", None) else float(rpe_raw)
            if done:
                if weight < 0:
                    errors.append(f"{pe.name_ru}, подход {idx + 1}: вес не может быть отрицательным.")
                if reps < 1:
                    errors.append(f"{pe.name_ru}, подход {idx + 1}: укажите минимум 1 повтор.")
                if weight > weight_limit:
                    warnings.append(
                        f"{pe.name_ru}, подход {idx + 1}: вес {weight:g} кг больше 2× массы тела "
                        f"({weight_limit:g} кг) — проверьте, всё ли введено верно."
                    )
            sets.append(SetLog(set_index=idx + 1, weight_kg=weight, reps=max(0, reps), rpe=rpe, done=done))
        if not sets:
            continue
        pain = bool(st.session_state.get(f"w|{eid}|pain", False))
        entries.append(
            ExerciseLog(
                exercise_id=eid,
                target_sets=pe.sets,
                target_rep_min=pe.rep_min,
                target_rep_max=pe.rep_max,
                target_weight_kg=pe.target_weight_kg,
                sets=sets,
                note=str(st.session_state.get(f"w|{eid}|note", "") or ""),
                pain=pain,
                pain_location=(st.session_state.get(f"w|{eid}|pain_loc") if pain else None),
                substituted_from=None,
            )
        )

    if not any(s.done for entry in entries for s in entry.sets):
        errors.append("Отметьте хотя бы один выполненный подход — иначе тренировку нечего анализировать.")

    readiness = Readiness(
        sleep_quality=int(st.session_state.get("wk_sleep", 3)),
        soreness=int(st.session_state.get("wk_soreness", 3)),
        energy=int(st.session_state.get("wk_energy", 3)),
        stress=int(st.session_state.get("wk_stress", 3)),
    )
    duration_raw = int(st.session_state.get("wk_duration", 0) or 0)
    duration = duration_raw if duration_raw > 0 else None
    log = WorkoutLog(
        log_id=f"{user_id}-{uuid4().hex[:10]}",
        user_id=user_id,
        plan_id=plan.plan_id,
        day_index=day.day_index,
        date=date.today().isoformat(),
        entries=entries,
        readiness=readiness,
        duration_min=duration,
        note=str(st.session_state.get("wk_note", "") or "").strip(),
    )
    return log, errors, warnings


def _clear_submission_state() -> None:
    S.clear_workout_draft()
    for key in ("wk_sleep", "wk_soreness", "wk_energy", "wk_stress", "wk_duration", "wk_note", "wk_errors", "wk_warnings"):
        st.session_state.pop(key, None)
    st.session_state["workout_context"] = None


def _set_workout_context(plan: WeekPlan, day: WorkoutDay) -> None:
    context = f"{plan.plan_id}:{day.day_index}"
    if st.session_state.get("workout_context") != context:
        S.clear_workout_draft()
        st.session_state["workout_context"] = context


def _render_adaptation(result: AdaptationResult) -> None:
    next_day = result.next_day
    C.hero(
        "Следующая тренировка обновлена",
        result.summary or "Агент проанализировал тренировку и обновил нагрузку.",
        eyebrow="Адаптация · после тренировки",
        chips=[
            next_day.title,
            f"≈ {next_day.estimated_minutes} мин",
            f"изменений: {len(result.changes)}",
            *(["есть флаги"] if result.flags else []),
        ],
    )
    for flag in result.flags:
        meta = L.FLAGS_RU.get(flag)
        if meta:
            title, tone, text = meta
            C.callout(text, title=title, tone=tone, icon="🚨" if tone == "danger" else "🔔")
        else:
            C.callout(f"Установлен флаг: {flag}", title="Обратите внимание", tone="warning")

    if result.changes:
        C.section_title("Что изменилось", kicker="Было → стало и почему", count=len(result.changes))
        C.changes_stack(result.changes)
    else:
        C.callout(
            "Оставляем план без изменений: подходы и самочувствие не дали повода менять нагрузку.",
            title="Без изменений",
            tone="success",
            icon="✅",
        )

    if result.citations:
        with st.expander(f"📚 Источники (база знаний) · {len(result.citations)}"):
            st.markdown("\n".join(f"- **{L.kb_title(doc_id)}** · `{doc_id}`" for doc_id in result.citations))

    C.section_title(f"Следующая тренировка · {next_day.title}", kicker="Превью", count=len(next_day.exercises))
    focus = L.muscle_names(next_day.focus_muscles)
    if focus:
        C.render(C.chips(focus))
    C.exercise_cards(next_day.exercises)

    if st.button("Понятно ✓", type="primary", key="adapt_ok"):
        st.session_state["pending_adaptation"] = None
        S.invalidate_data_cache()
        S.sync_active_plan()
        st.rerun()


def _log_volume(log: WorkoutLog) -> float:
    return sum(
        float(s.weight_kg or 0.0) * int(s.reps)
        for entry in log.entries
        for s in entry.sets
        if s.done
    )


def _day_title(plan: WeekPlan | None, day_index: int) -> str:
    if plan is not None:
        for day in plan.days:
            if day.day_index == day_index:
                return day.title
    return f"День {day_index}"


def _render_history(plan: WeekPlan | None, services: Any, user_id: str) -> None:
    history = services.get_history(user_id)
    if not history:
        C.empty_state(
            "История пока пуста",
            "Завершите первую тренировку — здесь появятся дата, объём нагрузки, длительность, "
            "самочувствие и подробности по каждому подходу.",
            icon="📜",
        )
        return
    logs = list(reversed(history))
    rows: list[list[str]] = []
    for log in logs:
        sets_done = sum(1 for entry in log.entries for s in entry.sets if s.done)
        pain = any(entry.pain for entry in log.entries)
        readiness = log.readiness
        rows.append(
            [
                C.e(L.format_date(log.date)),
                C.e(_day_title(plan, log.day_index)),
                C.e(str(len(log.entries))),
                C.e(str(sets_done)),
                C.e(L.format_number(_log_volume(log))),
                C.e(f"{log.duration_min} мин" if log.duration_min else "—"),
                (
                    C.badge("была боль", "danger", "🚨")
                    if pain
                    else C.badge(
                        f"сон {readiness.sleep_quality} · энергия {readiness.energy} · креп. {readiness.soreness}",
                        "muted",
                    )
                ),
            ]
        )
    C.section_title("История тренировок", kicker="Все завершённые занятия", count=len(logs))
    C.render(
        C.table_html(
            ["Дата", "День", "Упражнений", "Подходов", "Объём, кг", "Длительность", "Самочувствие"],
            rows,
            numeric_cols=(2, 3, 4),
        )
    )
    last_adaptation = services.get_last_adaptation(user_id)
    for idx, log in enumerate(logs):
        title = f"Детали · {L.format_date(log.date)} · {_day_title(plan, log.day_index)}"
        with st.expander(title):
            r = log.readiness
            C.render(
                C.chips(
                    [
                        f"Сон {r.sleep_quality}/5",
                        f"Крепатура {r.soreness}/5",
                        f"Энергия {r.energy}/5",
                        f"Стресс {r.stress}/5",
                        f"Длительность: {log.duration_min} мин" if log.duration_min else "Длительность: —",
                    ]
                )
            )
            if log.note:
                st.caption(log.note)
            for entry in log.entries:
                name = L.exercise_name(entry.exercise_id)
                if entry.pain:
                    C.callout(
                        f"Боль: {entry.pain_location or 'локация не указана'}. Упражнение будет заменено, "
                        "нагрузка не повышается.",
                        title=name,
                        tone="danger",
                        icon="🚨",
                    )
                set_rows: list[list[str]] = []
                for s in sorted(entry.sets, key=lambda x: x.set_index):
                    set_rows.append(
                        [
                            C.e(str(s.set_index)),
                            C.e(L.format_weight(s.weight_kg) if s.weight_kg is not None else "—"),
                            C.e(str(s.reps)),
                            C.e(f"{s.rpe:g}" if s.rpe is not None else "—"),
                            C.badge("выполнен", "success") if s.done else C.badge("пропущен", "muted"),
                        ]
                    )
                target = (
                    f"Цель: {entry.target_sets}×{entry.target_rep_min}–{entry.target_rep_max}, "
                    f"вес {L.format_weight(entry.target_weight_kg)}"
                )
                C.render(
                    '<div class="ga-card is-tight" style="margin-top:8px">'
                    f'<div class="ga-row-between"><div class="ga-card-title">{C.e(name)}</div>'
                    f'<span class="ga-small ga-muted">{C.e(target)}</span></div>'
                    + C.table_html(["Подход", "Вес", "Повторы", "RPE", "Статус"], set_rows, numeric_cols=(0, 1, 2, 3))
                    + "</div>"
                )
                if entry.note:
                    st.caption(f"Заметка: {entry.note}")
            if idx == 0 and last_adaptation is not None:
                st.markdown("**Адаптация после этой тренировки**")
                if last_adaptation.changes:
                    C.changes_stack(last_adaptation.changes)
                else:
                    C.callout(last_adaptation.summary or "Изменений нет.", title="Без изменений", tone="success")


def render() -> None:
    S.init_session()
    services = S.get_services()
    user_id = S.current_user_id()

    pending = st.session_state.get("pending_adaptation")
    if pending is not None:
        _render_adaptation(pending)
        return

    profile = S.guard_profile(icon="🏋️")
    if profile is None:
        return
    plan = S.guard_plan(icon="🏋️")
    if plan is None:
        return
    day = services.get_today_workout(user_id)
    if day is None:
        C.empty_state(
            "В плане пока нет тренировок",
            "Пересоберите программу в разделе «Программа» — агент добавит дни с упражнениями.",
            icon="🗓️",
            action_label="К программе",
            action_page="program",
        )
        return

    history = services.get_history(user_id)
    focus = L.muscle_names(day.focus_muscles)
    C.hero(
        day.title,
        f"Фокус: {', '.join(focus) if focus else 'всё тело'}. План «{L.VARIANT_RU.get(plan.variant, plan.variant)}» · "
        f"{L.split_title(plan.split_name)}. Вводите вес, повторы и RPE по каждому подходу — после завершения "
        "агент обновит следующую тренировку.",
        eyebrow="Тренировка · сегодня",
        chips=[
            f"День {day.day_index} из {len(plan.days)}",
            f"≈ {day.estimated_minutes} мин",
            f"{len(day.exercises)} упражнений",
            f"тренировка №{len(history) + 1}",
        ],
    )

    tab_today, tab_history = st.tabs([f"🏋️ Сегодня · {day.title}", f"🕘 История · {len(history)}"])
    with tab_today:
        _set_workout_context(plan, day)
        for err in st.session_state.get("wk_errors", []):
            C.callout(err, title="Проверьте данные тренировки", tone="danger", icon="⚠️")
        for warning in st.session_state.get("wk_warnings", []):
            C.callout(warning, title="Мягкая подсказка", tone="warning", icon="💡")

        C.section_title("Упражнения", kicker="Подходы, вес и RPE", count=len(day.exercises))
        for idx, pe in enumerate(day.exercises, start=1):
            _render_exercise_logger(pe, idx)

        C.section_title("Самочувствие", kicker="Как прошла тренировка")
        for key, default in READINESS_KEYS.items():
            st.session_state.setdefault(key, default)
        cols = st.columns(4)
        with cols[0]:
            st.slider("Сон", min_value=1, max_value=5, step=1, key="wk_sleep", help="1 — совсем не выспался, 5 — отлично выспался.")
        with cols[1]:
            st.slider("Крепатура", min_value=1, max_value=5, step=1, key="wk_soreness", help="1 — мышцы свежие, 5 — сильная крепатура.")
        with cols[2]:
            st.slider("Энергия", min_value=1, max_value=5, step=1, key="wk_energy", help="1 — сил нет, 5 — полон энергии.")
        with cols[3]:
            st.slider("Стресс", min_value=1, max_value=5, step=1, key="wk_stress", help="1 — спокойствие, 5 — очень высокий стресс.")
        st.caption(
            "Низкий сон или энергия (1–2) либо выраженная крепатура (4–5) включают разгрузочную тренировку: "
            "вес −10%, RPE ≤ 7, без повышений."
        )

        meta_cols = st.columns([1.1, 2.6])
        st.session_state.setdefault("wk_duration", int(day.estimated_minutes))
        with meta_cols[0]:
            st.number_input("Длительность, мин", min_value=0, max_value=300, step=5, key="wk_duration")
        with meta_cols[1]:
            st.text_input("Заметка к тренировке", key="wk_note", placeholder="Необязательно: как прошло занятие")

        if st.button("🏁 Завершить тренировку", type="primary", key="wk_submit"):
            log, errors, warnings = _build_log(user_id, plan, day, profile)
            if errors:
                st.session_state["wk_errors"] = errors
                st.session_state["wk_warnings"] = warnings
                st.rerun()
            st.session_state["wk_errors"] = []
            st.session_state["wk_warnings"] = warnings
            try:
                with C.loading_block("Анализируем тренировку и адаптируем план…"):
                    result = services.submit_workout(log)
            except Exception as exc:
                st.session_state["wk_errors"] = [f"Не удалось сохранить тренировку: {exc}"]
                st.rerun()
            st.session_state["pending_adaptation"] = result
            S.invalidate_data_cache()
            S.sync_active_plan()
            _clear_submission_state()
            st.rerun()
        st.caption(
            "После завершения агент применит правила прогрессии: рост веса при верхней границе повторов и RPE ≤ 8, "
            "удержание при недоборе, замену при боли, разгрузку при низкой готовности."
        )
        C.disclaimer(
            "При острой боли, головокружении, боли в груди или одышке остановите тренировку и обратитесь к врачу. "
            "gym-ai не ставит диагнозы и не заменяет консультацию специалиста.",
            title="Безопасность",
        )

    with tab_history:
        _render_history(plan, services, user_id)


if __name__ == "__main__":
    render()
