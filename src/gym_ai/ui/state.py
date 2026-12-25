"""Состояние сессии, доступ к сервисам и guard'ы навигации (U-0)."""

from __future__ import annotations

import os
from copy import deepcopy
from typing import Any, Iterable

import streamlit as st

from ..schemas import UserProfile, WeekPlan
from ..services import GymServices, reset_services
from ..storage import SqliteStore
from ..storage.db import default_db_path
from . import components as C

USER_ID = "demo"

SESSION_DEFAULTS: dict[str, Any] = {
    "user_id": USER_ID,
    "profile_complete": False,
    "active_plan_id": None,
    "pending_adaptation": None,
    "chat_pending": None,
    "chat_failed": None,
    "chat_limit": 50,
    "plan_options": None,
    "workout_rows": {},
    "workout_meta": {},
    "ob_step": 0,
    "ob_draft": None,
    "ob_editing": False,
    "needs_replan": False,
    "force_mocks": False,
    "program_notice": None,
    "progress_limit": 50,
}


@st.cache_resource(show_spinner=False)
def _build_services(db_path: str, use_mocks: bool) -> GymServices:
    store = SqliteStore(db_path)
    return GymServices(use_mocks=use_mocks, store=store)


def use_mocks_enabled() -> bool:
    return (os.getenv("USE_MOCKS", "1").strip() != "0") or bool(st.session_state.get("force_mocks"))


def get_services() -> GymServices:
    """Сервисы приложения (SQLite-store + mock/real retrieval по USE_MOCKS)."""
    db_path = str(default_db_path())
    services = _build_services(db_path, use_mocks_enabled())
    reset_services(services)
    return services


def init_session() -> None:
    for key, value in SESSION_DEFAULTS.items():
        st.session_state.setdefault(key, deepcopy(value))
    if not st.session_state.get("user_id"):
        st.session_state["user_id"] = USER_ID


def switch_account(user_id: str) -> None:
    for key in list(st.session_state):
        if key not in {"theme", "force_mocks"}:
            del st.session_state[key]
    st.session_state["user_id"] = user_id
    init_session()


def current_user_id() -> str:
    init_session()
    return str(st.session_state["user_id"])


def get_profile() -> UserProfile | None:
    return get_services().get_profile(current_user_id())


def get_active_plan() -> WeekPlan | None:
    return get_services().get_active_plan(current_user_id())


def sync_session() -> None:
    """Подтягивает profile_complete/active_plan_id из хранилища."""
    services = get_services()
    user_id = current_user_id()
    profile = services.get_profile(user_id)
    plan = services.get_active_plan(user_id)
    st.session_state["profile_complete"] = profile is not None
    st.session_state["active_plan_id"] = plan.plan_id if plan is not None else None


def sync_active_plan() -> None:
    plan = get_active_plan()
    st.session_state["active_plan_id"] = plan.plan_id if plan is not None else None


def go(page_key: str) -> None:
    from .navigation import get_page

    st.switch_page(get_page(page_key))


def guard_profile(*, icon: str = "🌱") -> UserProfile | None:
    profile = get_profile()
    if profile is None:
        C.empty_state(
            "Сначала заполним профиль",
            "Онбординг занимает пару минут: расскажите о цели, опыте, оборудовании и "
            "ограничениях — на этих данных строятся программа, питание и подсказки агента.",
            icon=icon,
            action_label="Пройти онбординг",
            action_page="onboarding",
            action_key="guard_profile",
        )
        return None
    return profile


def guard_plan(*, icon: str = "🗓️") -> WeekPlan | None:
    plan = get_active_plan()
    if plan is None:
        C.empty_state(
            "Программа ещё не выбрана",
            "Сгенерируйте 3 варианта недельного плана под ваш профиль и выберите подходящий — "
            "после этого откроется тренировка и адаптация.",
            icon=icon,
            action_label="Перейти к программе",
            action_page="program",
            action_key="guard_plan",
        )
        return None
    return plan


def data_version(user_id: str | None = None) -> str:
    """Отпечаток данных для ключей ``@st.cache_data`` (SQLite version_token или fallback)."""
    services = get_services()
    uid = user_id or current_user_id()
    store = getattr(services, "store", None)
    token_fn = getattr(store, "version_token", None)
    if callable(token_fn):
        try:
            return str(token_fn(uid))
        except Exception:
            pass
    try:
        return f"logs:{len(services.get_history(uid))}:plan:{st.session_state.get('active_plan_id')}"
    except Exception:
        return "0"


def invalidate_data_cache() -> None:
    try:
        st.cache_data.clear()
    except Exception:
        pass


def apply_agent_updates(updated_entities: Iterable[str]) -> list[str]:
    """Реакция на изменения от чат-агента: сброс кэшей и синхронизация плана."""
    entities = list(updated_entities or [])
    messages: list[str] = []
    if any(x in entities for x in ("plan", "nutrition", "plan_options")):
        invalidate_data_cache()
        if "plan" in entities or "plan_options" in entities:
            sync_active_plan()
        if "plan" in entities:
            messages.append("План обновлён — изменения уже в разделе «Тренировка».")
        if "nutrition" in entities:
            messages.append("План питания обновлён — загляните в раздел «Питание».")
        if "plan_options" in entities:
            messages.append("Новые варианты программы готовы в разделе «Программа».")
    return messages


def clear_workout_draft() -> None:
    st.session_state["workout_rows"] = {}
    st.session_state["workout_meta"] = {}
    for key in [k for k in st.session_state.keys() if str(k).startswith("w|")]:
        try:
            del st.session_state[key]
        except Exception:
            pass
