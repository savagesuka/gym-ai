"""Дашборд прогресса (U-6): вес, объём, посещаемость, рекорды и готовность."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from gym_ai.schemas import ProgressSummary, WorkoutLog
from gym_ai.ui import components as C
from gym_ai.ui import labels as L
from gym_ai.ui import state as S
from gym_ai.ui.theme import Theme, active_theme


@st.cache_data(show_spinner=False)
def _load_progress(user_id: str, version: str) -> tuple[ProgressSummary, list[WorkoutLog]]:
    services = S.get_services()
    return services.get_progress(user_id), services.get_history(user_id)


def _style_fig(fig: go.Figure, theme: Theme, *, height: int = 300) -> go.Figure:
    text = theme.colors["text"]
    text_2 = theme.colors["text_2"]
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=theme.font_stack.replace("'", ""), color=text, size=12),
        margin=dict(l=14, r=14, t=16, b=10),
        height=height,
        colorway=list(theme.plotly_colors),
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            automargin=True,
            linecolor=theme.plotly_zero,
            tickfont=dict(color=text_2, size=11),
        ),
        yaxis=dict(
            gridcolor=theme.plotly_grid,
            zeroline=True,
            automargin=True,
            zerolinecolor=theme.plotly_zero,
            tickfont=dict(color=text_2, size=11),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(color=text_2, size=11),
        ),
        hoverlabel=dict(
            bgcolor=theme.colors["surface"],
            bordercolor=theme.colors["border"],
            font=dict(family=theme.font_stack.replace("'", ""), color=text, size=12),
        ),
    )
    return fig


def _parse_date(raw: Any) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _iso_week(raw: Any) -> str | None:
    d = _parse_date(raw)
    if d is None:
        return None
    iso = d.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _short_week(raw: str) -> str:
    return raw.split("-W")[-1].lstrip("0") or raw


def _weight_figure(progress: ProgressSummary, theme: Theme) -> go.Figure | None:
    series = progress.weight_series
    if not series:
        return None
    xs = [w.date for w in series]
    ys = [float(w.weight_kg) for w in series]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines+markers",
            name="Вес",
            line=dict(color=theme.plotly_colors[0], width=3, shape="spline", smoothing=0.6),
            marker=dict(size=8, color=theme.colors["surface"], line=dict(color=theme.plotly_colors[0], width=3)),
            hovertemplate="%{x|%d.%m.%Y}<br>Вес: %{y:.1f} кг<extra></extra>",
        )
    )
    if len(ys) >= 2:
        try:
            x_idx = np.arange(len(ys), dtype=float)
            slope, intercept = np.polyfit(x_idx, np.array(ys, dtype=float), 1)
            trend_y = [float(round(slope * i + intercept, 2)) for i in x_idx]
            fig.add_trace(
                go.Scatter(
                    x=xs,
                    y=trend_y,
                    mode="lines",
                    name="Тренд",
                    line=dict(color=theme.plotly_colors[1], width=2, dash="dash"),
                    hovertemplate="Тренд: %{y:.1f} кг<extra></extra>",
                )
            )
        except Exception:
            pass
    fig.update_yaxes(title=None, ticksuffix=" кг")
    fig.update_xaxes(type="date", tickformat="%d.%m")
    return _style_fig(fig, theme, height=290)


def _volume_figure(progress: ProgressSummary, theme: Theme) -> go.Figure | None:
    items = [x for x in progress.weekly_volume if x.get("week")]
    if not items:
        return None
    xs = [_short_week(L.week_label(x["week"])) for x in items]
    ys = [float(x.get("volume_kg") or 0.0) for x in items]
    fig = go.Figure(
        go.Bar(
            x=xs,
            y=ys,
            marker=dict(color=theme.plotly_colors[0], line=dict(width=0)),
            hovertemplate="Неделя %{x}<br>Объём: %{y:.0f} кг<extra></extra>",
            name="Объём",
        )
    )
    fig.update_xaxes(type="category")
    fig.update_yaxes(ticksuffix=" кг", tickformat="d")
    return _style_fig(fig, theme, height=290)


def _attendance_figure(
    progress: ProgressSummary, history: list[WorkoutLog], theme: Theme
) -> go.Figure | None:
    planned_per_week = int(progress.adherence.get("planned_per_week") or 0)
    counts: dict[str, int] = {}
    for log in history:
        week = _iso_week(log.date)
        if week:
            counts[week] = counts.get(week, 0) + 1
    weeks = sorted(set(counts) | {str(x.get("week")) for x in progress.weekly_volume if x.get("week")})
    if not weeks:
        return None
    done = [counts.get(w, 0) for w in weeks]
    planned = [planned_per_week for _ in weeks]
    xs = [_short_week(w) for w in weeks]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=xs,
            y=done,
            name="Выполнено",
            marker=dict(color=theme.plotly_colors[2]),
            hovertemplate="Неделя %{x}<br>Выполнено: %{y}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=planned,
            name="План",
            mode="lines+markers",
            line=dict(color=theme.plotly_colors[1], width=2, dash="dot"),
            marker=dict(size=7),
            hovertemplate="Неделя %{x}<br>План: %{y}<extra></extra>",
        )
    )
    fig.update_xaxes(type="category")
    fig.update_yaxes(dtick=1, rangemode="tozero")
    fig.update_layout(barmode="group")
    return _style_fig(fig, theme, height=290)


def _readiness_figure(history: list[WorkoutLog], theme: Theme) -> go.Figure | None:
    buckets: dict[str, list[tuple[int, int, int, int]]] = {}
    for log in history:
        week = _iso_week(log.date)
        if not week:
            continue
        r = log.readiness
        buckets.setdefault(week, []).append((r.sleep_quality, r.soreness, r.energy, r.stress))
    if not buckets:
        return None
    weeks = sorted(buckets)
    xs = [_short_week(w) for w in weeks]
    series = [
        ("Сон", 0, theme.plotly_colors[0]),
        ("Энергия", 2, theme.plotly_colors[2]),
        ("Крепатура", 1, theme.plotly_colors[3]),
        ("Стресс", 3, theme.plotly_colors[5] if len(theme.plotly_colors) > 5 else theme.plotly_colors[1]),
    ]
    fig = go.Figure()
    for name, idx, color in series:
        ys = [round(sum(v[idx] for v in buckets[w]) / len(buckets[w]), 2) for w in weeks]
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="lines+markers",
                name=name,
                line=dict(color=color, width=2.5),
                marker=dict(size=6),
                hovertemplate=f"%{{x}} · {name}: %{{y:.1f}}/5<extra></extra>",
            )
        )
    fig.update_yaxes(range=[0.5, 5.5], dtick=1)
    return _style_fig(fig, theme, height=300)


def _render_body_weight(profile: Any, progress: ProgressSummary, user_id: str, services: Any, theme: Theme) -> None:
    C.section_title("Вес тела", kicker="Динамика и замеры")
    left, right = st.columns([1, 2.1])
    series = progress.weight_series
    with left:
        last_weight = float(series[-1].weight_kg) if series else float(profile.weight_kg)
        with st.form("body_weight_form", border=True):
            st.markdown("**Записать вес**")
            weight = st.number_input(
                "Вес, кг",
                min_value=35.0,
                max_value=300.0,
                value=last_weight,
                step=0.1,
                format="%.1f",
                key="bw_weight",
            )
            measured = st.date_input("Дата замера", value=date.today(), format="DD.MM.YYYY", key="bw_date")
            submitted = st.form_submit_button("💾 Сохранить вес")
        st.caption("Взвешивайтесь 1–2 раза в неделю в одинаковых условиях — так динамика точнее.")
        if submitted:
            try:
                services.add_body_weight(user_id, float(weight), measured.isoformat())
                S.invalidate_data_cache()
                st.toast("Вес сохранён", icon="✅")
                st.rerun()
            except Exception as exc:
                C.callout(f"Не удалось сохранить вес: {exc}", title="Ошибка", tone="danger")
        if series:
            diff = float(series[-1].weight_kg) - float(series[0].weight_kg)
            sign = "+" if diff > 0 else ""
            C.metrics(
                [
                    {"label": "Сейчас", "value": f"{L.fmt_dec(series[-1].weight_kg, 1)} кг", "hint": L.format_date(series[-1].date), "icon": "⚖️"},
                    {"label": "Изменение", "value": f"{sign}{L.fmt_dec(diff, 1)} кг", "hint": f"с {L.format_date(series[0].date)}", "icon": "📉" if diff <= 0 else "📈", "tone": "accent"},
                ]
            )
    with right:
        fig = _weight_figure(progress, theme)
        if fig is None:
            C.render(
                '<div class="ga-card" style="text-align:center;padding:34px 20px">'
                '<div class="ga-empty-icon">⚖️</div>'
                '<div class="ga-empty-title">Пока нет замеров веса</div>'
                '<p class="ga-empty-text">Запишите первый вес в форме слева — график динамики и тренд появятся сразу.</p>'
                "</div>"
            )
        else:
            st.plotly_chart(fig, theme=None, width="stretch", config={"displayModeBar": False})
            if len(series) == 1:
                st.caption("Пока одна точка — добавьте ещё один замер, чтобы увидеть тренд.")


def _pr_table(progress: ProgressSummary) -> None:
    C.section_title("Личные рекорды", kicker="Лучший расчётный 1ПМ (Epley)")
    if not progress.prs:
        C.render(
            '<div class="ga-card">'
            '<div class="ga-empty-title">Рекордов пока нет</div>'
            '<p class="ga-empty-text" style="margin:0 auto">Они появятся после первых выполненных подходов с весом больше нуля — '
            "e1RM считается по формуле Эпли: вес × (1 + повторы / 30).</p></div>"
        )
        return
    medals = {0: "🥇", 1: "🥈", 2: "🥉"}
    rows: list[list[str]] = []
    for idx, pr in enumerate(progress.prs):
        rows.append(
            [
                C.e(medals.get(idx, str(idx + 1))),
                C.e(str(pr.get("exercise_name") or L.exercise_name(str(pr.get("exercise_id", ""))))),
                C.e(f"{L.fmt_dec(pr.get('e1rm') or 0, 1)} кг"),
                C.e(f"{L.fmt_dec(pr.get('weight_kg') or 0, 0)} кг × {int(pr.get('reps') or 0)}"),
            ]
        )
    C.render(
        C.table_html(
            ["Место", "Упражнение", "e1RM", "Лучший подход"],
            rows,
            highlight_rows=(0,),
            numeric_cols=(2, 3),
            strong_cols=(2,),
        )
    )


def render() -> None:
    S.init_session()
    profile = S.guard_profile(icon="📈")
    if profile is None:
        return
    services = S.get_services()
    user_id = S.current_user_id()
    version = S.data_version(user_id)
    progress, history = _load_progress(user_id, version)
    theme = active_theme()

    adherence = progress.adherence or {}
    logged = int(adherence.get("workouts_logged") or len(history))
    weeks = int(adherence.get("weeks") or 0)
    adherence_pct = int(round(100 * float(adherence.get("adherence") or 0.0)))
    C.hero(
        "Ваш прогресс",
        "Вес тела, объём нагрузки, посещаемость, личные рекорды и средняя готовность — "
        "всё строится из ваших тренировок и замеров. Добавляйте вес и завершайте тренировки, "
        "чтобы графики становились точнее.",
        eyebrow="Прогресс · дашборд",
        chips=[
            L.GOAL_RU.get(profile.goal, profile.goal),
            f"тренировок: {logged}",
            f"недель: {weeks}",
            f"посещаемость: {adherence_pct}%",
        ],
    )
    if progress.summary:
        C.callout(progress.summary, title="Сводка от агента", tone="accent", icon="🤖")

    _render_body_weight(profile, progress, user_id, services, theme)

    C.section_title("Нагрузка и посещаемость", kicker="По неделям")
    vol_col, att_col = st.columns(2)
    with vol_col:
        st.markdown("**Объём нагрузки, кг**")
        vol_fig = _volume_figure(progress, theme)
        if vol_fig is None:
            C.render(
                '<div class="ga-card"><div class="ga-empty-title">Нет данных об объёме</div>'
                '<p class="ga-empty-text" style="margin:0 auto">Объём = сумма «вес × повторы» по выполненным подходам. '
                "Завершите тренировку — столбцы появятся здесь.</p></div>"
            )
        else:
            st.plotly_chart(vol_fig, theme=None, width="stretch", config={"displayModeBar": False})
    with att_col:
        st.markdown("**Посещаемость: выполнено / план**")
        att_fig = _attendance_figure(progress, history, theme)
        if att_fig is None:
            C.render(
                '<div class="ga-card"><div class="ga-empty-title">Пока нет тренировок</div>'
                '<p class="ga-empty-text" style="margin:0 auto">Завершите первую тренировку — график покажет, '
                "сколько занятий выполнено относительно плана.</p></div>"
            )
        else:
            st.plotly_chart(att_fig, theme=None, width="stretch", config={"displayModeBar": False})
        if adherence:
            C.render(
                C.chips(
                    [
                        f"Выполнено: {logged}",
                        f"План: {int(adherence.get('planned_total') or 0)}",
                        f"Недель: {weeks}",
                        f"Посещаемость: {adherence_pct}%",
                    ]
                )
            )

    _pr_table(progress)

    C.section_title("Готовность", kicker="Сон, энергия, крепатура и стресс по неделям")
    readiness_fig = _readiness_figure(history, theme)
    if readiness_fig is None:
        if progress.readiness_avg:
            C.metrics(
                [
                    {"label": "Сон", "value": f"{progress.readiness_avg.get('sleep_quality', 0):.1f}/5", "icon": "😴"},
                    {"label": "Крепатура", "value": f"{progress.readiness_avg.get('soreness', 0):.1f}/5", "icon": "💪"},
                    {"label": "Энергия", "value": f"{progress.readiness_avg.get('energy', 0):.1f}/5", "icon": "⚡"},
                    {"label": "Стресс", "value": f"{progress.readiness_avg.get('stress', 0):.1f}/5", "icon": "🧘"},
                ]
            )
        else:
            C.render(
                '<div class="ga-card"><div class="ga-empty-title">Готовность ещё не оценивалась</div>'
                '<p class="ga-empty-text" style="margin:0 auto">Оценивайте сон, крепатуру, энергию и стресс '
                "в конце каждой тренировки — здесь появится динамика по неделям.</p></div>"
            )
    else:
        st.plotly_chart(readiness_fig, theme=None, width="stretch", config={"displayModeBar": False})
        st.caption("Средние оценки по неделям (1–5). Низкий сон или энергия, высокая крепатура включают разгрузку.")

    if not history and not progress.weight_series:
        C.empty_state(
            "Дашборд наполнится после первых шагов",
            "Запишите вес и завершите тренировку в разделе «Тренировка» — все виджеты оживут автоматически.",
            icon="📈",
            action_label="К тренировке",
            action_page="workout",
            action_key="progress_to_workout",
        )


if __name__ == "__main__":
    render()
