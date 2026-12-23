"""Общие UI-компоненты gym-ai (U-0): герой, карточки, бейджи, состояния, дисклеймеры."""

from __future__ import annotations

import html
from contextlib import contextmanager
from typing import Any, Iterable, Iterator, Sequence

import streamlit as st

from ..schemas import Change, PlanExercise
from . import labels as L
from .theme import active_theme


def e(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def render(fragment: str) -> None:
    st.html(fragment)


def stack(parts: Iterable[str]) -> str:
    items = [p for p in parts if p]
    return '<div class="ga-stack">' + "".join(items) + "</div>"


def hero(
    title: str,
    subtitle: str = "",
    *,
    eyebrow: str = "",
    emoji: str | None = None,
    chips: Sequence[str] = (),
) -> None:
    theme = active_theme()
    emoji_html = f'<div class="ga-hero-emoji">{e(emoji or theme.hero_emoji)}</div>' if (emoji or theme.hero_emoji) else ""
    chips_html = ""
    if chips:
        chips_html = '<div class="ga-hero-chips">' + "".join(f'<span class="ga-hero-chip">{e(c)}</span>' for c in chips) + "</div>"
    render(
        '<div class="ga-hero"><div class="ga-hero-inner">'
        + (f'<div class="ga-hero-eyebrow">{e(eyebrow)}</div>' if eyebrow else "")
        + f'<div class="ga-hero-title">{e(title)}</div>'
        + (f'<p class="ga-hero-sub">{e(subtitle)}</p>' if subtitle else "")
        + chips_html
        + f"</div>{emoji_html}</div>"
    )


def section_title(title: str, *, kicker: str = "", count: int | None = None, icon: str = "") -> None:
    count_html = f'<span class="ga-count">{count}</span>' if count is not None else ""
    render(
        '<div class="ga-section"><div>'
        + (f'<div class="ga-section-kicker">{e(kicker)}</div>' if kicker else "")
        + f'<div class="ga-section-title">{e(icon) + " " if icon else ""}{e(title)}{count_html}</div>'
        + "</div></div>"
    )


def badge(text: str, tone: str = "", icon: str = "") -> str:
    cls = f"ga-badge is-{tone}" if tone else "ga-badge"
    return f'<span class="{cls}">{e(icon) + " " if icon else ""}{e(text)}</span>'


def chips(items: Iterable[str], *, icon: str = "") -> str:
    items = [x for x in items if x]
    if not items:
        return ""
    return '<div class="ga-chips">' + "".join(
        f'<span class="ga-chip">{e(icon) + " " if icon else ""}{e(item)}</span>' for item in items
    ) + "</div>"


def metric_html(label: str, value: str, hint: str = "", *, icon: str = "", tone: str = "") -> str:
    cls = f"ga-metric is-{tone}" if tone else "ga-metric"
    label_html = f"{e(icon)} {e(label)}" if icon else e(label)
    return (
        f'<div class="{cls}">'
        f'<div class="ga-metric-label">{label_html}</div>'
        f'<div class="ga-metric-value">{e(value)}</div>'
        + (f'<div class="ga-metric-hint">{e(hint)}</div>' if hint else "")
        + "</div>"
    )


def metrics(items: Sequence[dict[str, str]], *, cols: int | None = None) -> None:
    cards = "".join(
        metric_html(
            item.get("label", ""),
            item.get("value", ""),
            item.get("hint", ""),
            icon=item.get("icon", ""),
            tone=item.get("tone", ""),
        )
        for item in items
    )
    cls = f"ga-metrics is-{cols}" if cols else "ga-metrics"
    render(f'<div class="{cls}">{cards}</div>')


_CALLOUT_ICONS = {"info": "ℹ️", "warning": "⚠️", "danger": "🚨", "success": "✅", "accent": "💡"}


def callout_html(text: str, *, title: str = "", tone: str = "info", icon: str | None = None) -> str:
    icon_value = icon if icon is not None else _CALLOUT_ICONS.get(tone, "ℹ️")
    return (
        f'<div class="ga-callout is-{e(tone)}">'
        f'<div class="ga-callout-icon">{e(icon_value)}</div>'
        "<div>"
        + (f'<div class="ga-callout-title">{e(title)}</div>' if title else "")
        + f'<div class="ga-callout-text">{e(text)}</div>'
        + "</div></div>"
    )


def callout(text: str, *, title: str = "", tone: str = "info", icon: str | None = None) -> None:
    render(callout_html(text, title=title, tone=tone, icon=icon))


def disclaimer(text: str, *, title: str = "Важно") -> None:
    callout(text, title=title, tone="accent", icon="🛡️")


def empty_state(
    title: str,
    text: str,
    *,
    icon: str = "✨",
    action_label: str | None = None,
    action_page: str | None = None,
    action_key: str | None = None,
) -> None:
    render(
        '<div class="ga-empty">'
        f'<div class="ga-empty-icon">{e(icon)}</div>'
        f'<div class="ga-empty-title">{e(title)}</div>'
        f'<p class="ga-empty-text">{e(text)}</p>'
        "</div>"
    )
    if action_label and action_page:
        if st.button(action_label, type="primary", key=action_key or f"empty_action_{action_page}"):
            from .state import go

            go(action_page)


def error_state(title: str, text: str, *, retry_label: str | None = "Повторить", key: str = "retry") -> bool:
    render(callout_html(text, title=title, tone="danger", icon="🚨"))
    if retry_label:
        return bool(st.button(retry_label, key=key))
    return False


@contextmanager
def loading_block(text: str) -> Iterator[None]:
    with st.spinner(text):
        yield


def mode_banner(use_mocks: bool) -> None:
    if use_mocks:
        render(
            '<span class="ga-modebar"><span class="ga-modebar-dot"></span>'
            "Демо-режим: данные-заглушки</span>"
        )
    else:
        render(
            '<span class="ga-modebar is-live"><span class="ga-modebar-dot"></span>'
            "Онлайн-режим: реальные сервисы</span>"
        )


def _exercise_meta_chips(pe: PlanExercise) -> str:
    reps = f"{pe.rep_min}–{pe.rep_max}" if pe.rep_min != pe.rep_max else str(pe.rep_min)
    parts = [f"{pe.sets} × {reps} повт."]
    if pe.target_weight_kg is not None:
        parts.append(f"Вес {L.format_weight(pe.target_weight_kg)}")
    else:
        parts.append("Вес: подбор")
    if pe.target_reps is not None:
        parts.append(f"Цель: {pe.target_reps} повт.")
    parts.append(f"Отдых {L.format_rest(pe.rest_sec)}")
    if pe.rir is not None:
        parts.append(f"RIR {pe.rir}")
    return chips(parts)


def exercise_details_html(pe: PlanExercise) -> str:
    info = L.exercise_info(pe.exercise_id)
    technique = [str(step).strip() for step in (info.get("technique") or []) if str(step).strip()]
    mistakes = [str(step).strip() for step in (info.get("mistakes") or []) if str(step).strip()]
    tags = [L.load_tag_name(tag) for tag in (info.get("contraindications") or [])]
    muscles = L.muscle_names(info.get("primary_muscles") or [])
    equipment = [L.equipment_name(x) for x in (info.get("equipment") or [])]
    if not technique and not pe.technique_short and not mistakes:
        return ""
    body = ""
    if pe.technique_short and not technique:
        body += f"<p>{e(pe.technique_short)}</p>"
    if technique:
        body += "<strong>Техника</strong><ol class=\"ga-tech\">" + "".join(f"<li>{e(step)}</li>" for step in technique) + "</ol>"
    if mistakes:
        body += "<strong>Частые ошибки</strong><ul class=\"ga-tech\">" + "".join(f"<li>{e(m)}</li>" for m in mistakes) + "</ul>"
    extra: list[str] = []
    if muscles:
        extra.append("Мышцы: " + ", ".join(muscles))
    if equipment:
        extra.append("Оборудование: " + ", ".join(equipment))
    if tags:
        extra.append("Нагрузка: " + ", ".join(tags))
    if extra:
        body += "<p>" + "<br>".join(e(x) for x in extra) + "</p>"
    return (
        '<details class="ga-details"><summary>Техника и частые ошибки</summary>'
        f'<div class="ga-details-body">{body}</div></details>'
    )


def exercise_card_html(pe: PlanExercise, index: int | None = None, *, show_details: bool = True) -> str:
    index_html = f'<div class="ga-exercise-index">{index}</div>' if index is not None else ""
    note_html = f'<div class="ga-exercise-note">{e(pe.note)}</div>' if pe.note else ""
    details_html = exercise_details_html(pe) if show_details else ""
    return (
        '<div class="ga-exercise"><div class="ga-exercise-top">'
        f"{index_html}"
        '<div class="ga-exercise-main">'
        f'<div class="ga-exercise-name">{e(pe.name_ru)}</div>'
        f"{_exercise_meta_chips(pe)}"
        f"{note_html}{details_html}"
        "</div></div></div>"
    )


def exercise_card(pe: PlanExercise, index: int | None = None, *, show_details: bool = True) -> None:
    render(exercise_card_html(pe, index, show_details=show_details))


def exercise_cards(exercises: Sequence[PlanExercise], *, start_index: int = 1, show_details: bool = True) -> None:
    cards = [
        exercise_card_html(pe, start_index + idx, show_details=show_details)
        for idx, pe in enumerate(exercises)
    ]
    render(stack(cards))


def change_card_html(change: Change) -> str:
    label, icon, tone = L.change_badge(change)
    reason_html = f'<div class="ga-change-reason">{e(change.reason)}</div>' if change.reason else ""
    if change.change_type == "replace":
        old_name, new_name = L.change_values(change)
        top_html = f'<div class="ga-change-top">{badge(label, tone, icon)}</div>'
        values_html = (
            '<div class="ga-change-values">'
            f'<span class="ga-change-old is-name">{e(old_name)}</span>'
            '<span class="ga-change-arrow">→</span>'
            f'<span class="ga-change-new">{e(new_name)}</span>'
            "</div>"
        )
    else:
        top_html = (
            '<div class="ga-change-top">'
            f'{badge(label, tone, icon)}<span class="ga-change-name">{e(L.change_title(change))}</span>'
            "</div>"
        )
        old_text, new_text = L.change_values(change)
        if old_text == new_text:
            values_html = f'<div class="ga-change-values"><span class="ga-change-new">{e(new_text)}</span></div>'
        else:
            values_html = (
                '<div class="ga-change-values">'
                f'<span class="ga-change-old">{e(old_text)}</span>'
                '<span class="ga-change-arrow">→</span>'
                f'<span class="ga-change-new">{e(new_text)}</span>'
                "</div>"
            )
    return (
        f'<div class="ga-change is-{e(tone)}">'
        f'<div class="ga-change-icon">{e(icon)}</div>'
        '<div class="ga-change-body">'
        f"{top_html}{values_html}{reason_html}"
        "</div></div>"
    )


def changes_stack(changes: Sequence[Change]) -> None:
    render(stack(change_card_html(c) for c in changes))


def table_html(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    highlight_rows: Iterable[int] = (),
    numeric_cols: Iterable[int] = (),
    strong_cols: Iterable[int] = (),
) -> str:
    highlight = set(highlight_rows)
    numeric = set(numeric_cols)
    strong = set(strong_cols)
    head = "".join(
        f'<th class="{"is-num" if idx in numeric else ""}">{e(h)}</th>' for idx, h in enumerate(headers)
    )
    body_rows: list[str] = []
    for r_idx, row in enumerate(rows):
        cls = ' class="is-highlight"' if r_idx in highlight else ""
        cells = "".join(
            f'<td class="{" ".join(x for x in ("is-num" if c_idx in numeric else "", "is-strong" if c_idx in strong else "") if x)}">{cell}</td>'
            for c_idx, cell in enumerate(row)
        )
        body_rows.append(f"<tr{cls}>{cells}</tr>")
    return (
        '<div class="ga-table-wrap"><table class="ga-table">'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div>"
    )


def kv_grid_html(items: Sequence[tuple[str, str]]) -> str:
    cells = "".join(
        f'<div class="ga-kv-item"><div class="ga-kv-label">{e(label)}</div><div class="ga-kv-value">{value}</div></div>'
        for label, value in items
    )
    return f'<div class="ga-kv">{cells}</div>'


def steps_html(steps: Sequence[str], current: int) -> str:
    parts: list[str] = []
    for idx, label in enumerate(steps, start=1):
        if idx - 1 < current:
            cls, dot = "ga-step is-done", "✓"
        elif idx - 1 == current:
            cls, dot = "ga-step is-active", str(idx)
        else:
            cls, dot = "ga-step", str(idx)
        parts.append(f'<div class="{cls}"><span class="ga-step-dot">{dot}</span>{e(label)}</div>')
        if idx < len(steps):
            parts.append('<span class="ga-step-line"></span>')
    return '<div class="ga-steps">' + "".join(parts) + "</div>"


def bars_html(rows: Sequence[dict[str, Any]]) -> str:
    items: list[str] = []
    for row in rows:
        pct = max(0.0, min(100.0, float(row.get("pct", 0))))
        cls = row.get("cls", "")
        if row.get("over"):
            cls = (cls + " is-over").strip()
        items.append(
            '<div class="ga-bar-row">'
            f'<div class="ga-bar-head"><span>{e(row.get("label", ""))}</span><span>{e(row.get("value_text", ""))}</span></div>'
            f'<div class="ga-bar"><div class="ga-bar-fill {e(cls)}" style="width:{pct:.1f}%"></div></div>'
            "</div>"
        )
    return '<div class="ga-bars">' + "".join(items) + "</div>"


def sidebar_brand_html() -> str:
    theme = active_theme()
    return (
        '<div class="ga-side-brand">'
        f'<div><div class="ga-side-title">{e(theme.emoji)} gym-ai</div>'
        f'<div class="ga-side-sub">{e(theme.title)} · {e(theme.tagline)}</div></div>'
        "</div>"
    )


def sidebar_user_html(profile: Any, plan: Any = None) -> str:
    name = str(getattr(profile, "name", "") or "Пользователь")
    initials = "".join(part[0] for part in name.split()[:2]).upper() or "G"
    goal = L.GOAL_RU.get(getattr(profile, "goal", ""), "")
    if plan is not None:
        meta = f"{goal} · {plan.days_per_week} дн/нед · {L.VARIANT_RU.get(plan.variant, plan.variant)}"
    else:
        meta = f"{goal} · план не выбран"
    return (
        '<div class="ga-side-card"><div class="ga-side-label">Профиль</div>'
        '<div class="ga-side-user">'
        f'<div class="ga-side-avatar">{e(initials)}</div>'
        f'<div><div class="ga-side-name">{e(name)}</div><div class="ga-side-meta">{e(meta)}</div></div>'
        "</div></div>"
    )
