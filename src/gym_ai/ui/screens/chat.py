"""Чат с агентом (U-7): история, подсказки, действия, источники и обработка ошибок."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

from gym_ai.schemas import AgentReply
from gym_ai.ui import components as C
from gym_ai.ui import labels as L
from gym_ai.ui import state as S

WELCOME_TEXT = (
    "Привет! Я — ИИ-ассистент gym-ai. Помогу с программой, питанием и прогрессом.\n\n"
    "- заменю упражнение, если болит колено, плечо или поясница;\n"
    "- перестрою возврат после болезни или перерыва;\n"
    "- объясню, почему изменился вес или нагрузка;\n"
    "- пересмотрю питание и заменю блюдо;\n"
    "- покажу сводку прогресса.\n\n"
    "Напишите запрос своими словами или выберите подсказку ниже."
)


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _action_line(action: dict[str, Any]) -> tuple[str, str]:
    tool = str(action.get("tool") or "")
    label = L.TOOL_RU.get(tool, tool or "Действие")
    detail = ""
    if tool == "substitute_exercise":
        old = L.exercise_name(str(action.get("old") or ""), str(action.get("old") or ""))
        new = L.exercise_name(str(action.get("new") or ""), str(action.get("new") or ""))
        detail = f"{old} → {new}"
    elif tool == "swap_meal":
        detail = "Блюдо заменено на альтернативу с близким КБЖУ"
    elif tool == "generate_plan_options":
        detail = f"Подготовлено вариантов: {action.get('count', '—')}. Откройте раздел «Программа»."
    elif tool == "return_protocol":
        detail = str(action.get("summary") or "Вес −10%, минус один подход на первую неделю.")
    elif tool == "shift_days":
        detail = str(action.get("summary") or "Пропущенный день перенесён в конец недели.")
    elif tool == "generate_nutrition_plan":
        detail = str(action.get("summary") or "Меню на 7 дней готово — откройте «Питание».")
    elif tool == "calc_nutrition":
        detail = str(action.get("summary") or "Расчёт КБЖУ под цель.")
    elif tool == "get_progress":
        detail = str(action.get("summary") or "Сводка прогресса.")
    elif action.get("summary"):
        detail = str(action["summary"])
    if detail.strip().lower().rstrip(".") == label.strip().lower():
        detail = ""
    return label, detail


def _actions_html(actions: list[dict[str, Any]]) -> str:
    if not actions:
        return ""
    chips: list[str] = []
    for action in actions:
        label, detail = _action_line(action)
        chips.append(
            '<div class="ga-action-chip"><span>⚙️</span><div>'
            f"<strong>{_esc(label)}</strong>"
            + (f'<div class="ga-small ga-muted">{_esc(detail)}</div>' if detail else "")
            + "</div></div>"
        )
    return '<div class="ga-actions"><div class="ga-kv-label">Действия агента</div>' + "".join(chips) + "</div>"


def _citations_html(citations: list[dict[str, Any]]) -> str:
    if not citations:
        return ""
    items: list[str] = []
    for citation in citations:
        if hasattr(citation, "model_dump"):
            citation = citation.model_dump()
        title = str(citation.get("title") or L.kb_title(citation.get("id")))
        text = " ".join(str(citation.get("text") or "").split())[:300]
        source = str(citation.get("source") or "")
        items.append(
            '<div class="ga-source">'
            f'<div class="ga-source-title">{_esc(title)}</div>'
            f'<div class="ga-source-text">{_esc(text)}</div>'
            + (f'<div class="ga-small ga-muted">{_esc(source)}</div>' if source else "")
            + "</div>"
        )
    return (
        f'<details class="ga-details"><summary>Источники (база знаний) · {len(citations)}</summary>'
        f'<div class="ga-details-body">{"".join(items)}</div></details>'
    )


def _autoscroll() -> None:
    try:
        st.iframe(
            """<script>
            const doc = window.parent.document;
            const main = doc.querySelector('[data-testid="stMain"]');
            if (main) { main.scrollTo(0, main.scrollHeight); }
            window.parent.scrollTo(0, doc.body.scrollHeight);
            </script>""",
            height=1,
        )
    except Exception:
        pass


def _last_reply_payload(reply: AgentReply, user_message: str) -> dict[str, Any]:
    return {
        "user_message": user_message,
        "text": reply.text,
        "intent": reply.intent,
        "actions": reply.actions,
        "citations": [doc.model_dump() for doc in reply.citations],
        "updated_entities": reply.updated_entities,
    }


def render() -> None:
    S.init_session()
    profile = S.guard_profile(icon="💬")
    if profile is None:
        return
    services = S.get_services()
    user_id = S.current_user_id()

    C.hero(
        "Спросите агента",
        "Опишите ситуацию своими словами: «замени присед из-за колена», «заболел на неделю», "
        "«почему изменился вес?», «пересмотри питание». Агент выполнит действие, объяснит причину "
        "и покажет источники из базы знаний.",
        eyebrow="Чат · агент gym-ai",
        chips=["действия в плане и питании", "источники из базы знаний", "история сохраняется"],
    )
    C.callout(
        "Ассистент не ставит диагнозы и не заменяет врача. При острой боли, травме или плохом "
        "самочувствии остановитесь и обратитесь к специалисту.",
        title="Ограничения ассистента",
        tone="accent",
        icon="🛡️",
    )

    pending: str | None = st.session_state.get("chat_pending")
    failed: str | None = st.session_state.get("chat_failed")
    busy = bool(pending)

    if not busy and not failed:
        st.markdown("**Быстрые подсказки**")
        row1 = st.columns(3)
        row2 = st.columns(3)
        for idx, suggestion in enumerate(L.CHAT_SUGGESTIONS):
            container = row1[idx] if idx < 3 else row2[idx - 3]
            with container:
                if st.button(suggestion, key=f"chat_suggest_{idx}", width="stretch"):
                    st.session_state["chat_pending"] = suggestion
                    st.session_state["chat_failed"] = None
                    st.rerun()

    history = services.get_chat_history(user_id)
    limit = int(st.session_state.get("chat_limit", 50) or 50)
    if len(history) > limit:
        hidden = len(history) - limit
        if st.button(f"Показать раньше (ещё {hidden})", key="chat_more"):
            st.session_state["chat_limit"] = limit + 50
            st.rerun()
    visible = history[-limit:] if limit > 0 else history

    last_reply = st.session_state.get("chat_last_reply") or {}
    last_assistant_idx: int | None = None
    for idx, message in enumerate(visible):
        if message.get("role") == "assistant":
            last_assistant_idx = idx

    if not visible and not pending and not failed:
        with st.chat_message("assistant", avatar="🤖"):
            st.markdown(WELCOME_TEXT)

    for idx, message in enumerate(visible):
        role = str(message.get("role") or "assistant")
        with st.chat_message(role, avatar="🤖" if role == "assistant" else "👤"):
            st.markdown(str(message.get("content") or ""))
            actions = message.get("actions") or []
            if role == "assistant" and actions:
                C.render(_actions_html(actions))
            if role == "assistant" and idx == last_assistant_idx and last_reply.get("citations"):
                C.render(_citations_html(last_reply["citations"]))

    if failed:
        with st.chat_message("user", avatar="👤"):
            st.markdown(failed)
        with st.chat_message("assistant", avatar="🤖"):
            C.callout(
                "Не получилось получить ответ, попробуйте ещё раз.",
                title="Ошибка",
                tone="danger",
                icon="⚠️",
            )
            error_text = st.session_state.get("chat_failed_error")
            if error_text:
                st.caption(f"Техническая информация: {error_text}")
            if st.button("Повторить", type="primary", key="chat_retry"):
                st.session_state["chat_pending"] = failed
                st.session_state["chat_failed"] = None
                st.session_state["chat_failed_error"] = None
                st.rerun()

    updates = st.session_state.pop("chat_updates", None)
    if updates:
        for message in updates:
            C.callout(message, tone="success", icon="🔔")

    if pending:
        with st.chat_message("user", avatar="👤"):
            st.markdown(pending)
        with st.chat_message("assistant", avatar="🤖"):
            with st.spinner("Агент думает…"):
                try:
                    reply = services.ask_agent(user_id, pending)
                except Exception as exc:
                    st.session_state["chat_failed"] = pending
                    st.session_state["chat_failed_error"] = str(exc)
                    st.session_state["chat_pending"] = None
                    st.rerun()
                st.session_state["chat_last_reply"] = _last_reply_payload(reply, pending)
                st.session_state["chat_pending"] = None
                st.session_state["chat_failed"] = None
                st.session_state["chat_failed_error"] = None
                updates = S.apply_agent_updates(reply.updated_entities)
                st.session_state["chat_updates"] = updates or None
                S.sync_session()
                st.rerun()
        _autoscroll()
        return

    prompt = st.chat_input("Напишите агенту: например, «замени присед из-за колена»")
    if prompt and prompt.strip():
        st.session_state["chat_pending"] = prompt.strip()
        st.session_state["chat_failed"] = None
        st.session_state["chat_failed_error"] = None
        st.rerun()
    if visible or failed:
        _autoscroll()


if __name__ == "__main__":
    render()
