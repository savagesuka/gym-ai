"""Точка входа Streamlit-приложения gym-ai (U-0…U-7).

Запуск из корня репозитория:
    streamlit run src/gym_ai/ui/app.py
    streamlit run src/gym_ai/ui/app.py        (тема переключается в сайдбаре или ?theme=theme1|theme2 в URL)
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from gym_ai.ui import components as C  # noqa: E402
from gym_ai.ui import state as S  # noqa: E402
from gym_ai.ui.navigation import build_navigation  # noqa: E402
from gym_ai.ui.theme import (  # noqa: E402
    THEME_ORDER,
    apply_theme,
    asset_path,
    get_theme,
    resolve_theme_key,
    set_theme,
)


def _render_service_error(exc: Exception) -> None:
    C.hero(
        "Не удалось запустить сервисы",
        "Приложение работает в реальном режиме (USE_MOCKS=0), но один из сервисов не инициализировался. "
        "Проверьте индекс и переменные окружения — или переключитесь в демо-режим.",
        eyebrow="Ошибка запуска",
        emoji="⚠️",
    )
    C.callout(str(exc), title="Техническая информация", tone="danger", icon="🚨")
    C.callout(
        "Соберите индекс: python scripts/build_index.py --exercises data/exercises.json --kb data/kb "
        "--out artifacts/index. Проверьте LLM_* в .env. Либо нажмите кнопку ниже — приложение "
        "запустится в демо-режиме с данными-заглушками (USE_MOCKS=1).",
        title="Как исправить",
        tone="info",
        icon="🛠️",
    )
    if st.button("Перейти в демо-режим (mock)", type="primary", key="fallback_mock"):
        st.session_state["force_mocks"] = True
        st.cache_resource.clear()
        st.rerun()


def _render_sidebar(services: object, theme_key: str) -> None:
    repo = services.store.repo
    current = S.current_user_id()
    accounts = sorted({S.USER_ID, current, *repo.list_accounts()}, key=str.casefold)
    selected = st.selectbox("Аккаунт", accounts, index=accounts.index(current), key="account_picker")
    if selected and selected != current:
        S.switch_account(selected)
        st.rerun()
    with st.expander("Создать аккаунт"):
        st.caption("Локальные аккаунты без пароля доступны всем пользователям приложения.")
        with st.form("create_account"):
            name = st.text_input("Логин", max_chars=32, key="account_name")
            if st.form_submit_button("Создать", key="account_create"):
                try:
                    account = repo.create_account(name)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    S.switch_account(account)
                    S.go("onboarding")

    st.html('<div class="ga-side-label" style="margin-top:4px">Темы</div>')
    for key in THEME_ORDER:
        option = get_theme(key)
        active = key == theme_key
        if st.button(
            option.title,
            key=f"theme_btn_{key}",
            type="primary" if active else "secondary",
            width="stretch",
            help=option.tagline,
        ):
            if not active:
                set_theme(key)
                st.rerun()
    user_id = S.current_user_id()
    profile = services.get_profile(user_id)  # type: ignore[attr-defined]
    plan = services.get_active_plan(user_id)  # type: ignore[attr-defined]
    if profile is not None:
        st.html(C.sidebar_user_html(profile, plan))
    else:
        st.html(
            '<div class="ga-side-card"><div class="ga-side-label">Профиль</div>'
            '<div class="ga-side-note">Профиль ещё не заполнен — начните с онбординга.</div></div>'
        )
    st.html(
        '<div class="ga-side-card"><div class="ga-side-label">О проекте</div>'
        '<p class="ga-side-note">Учебный сервис: нейропоиск + RAG-агент для тренировок и питания. '
        "Не медицинский сервис и не заменяет врача.</p></div>"
    )


def main() -> None:
    theme_key = resolve_theme_key()
    theme = get_theme(theme_key)
    st.set_page_config(
        page_title="gym-ai · тренировки и питание",
        page_icon=asset_path(theme.icon_file),
        layout="wide",
        initial_sidebar_state="auto",
    )
    apply_theme(theme)
    try:
        st.logo(asset_path(theme.logo_file), icon_image=asset_path(theme.icon_file), size="large")
    except Exception:
        pass

    S.init_session()
    try:
        services = S.get_services()
    except Exception as exc:
        _render_service_error(exc)
        st.stop()
        return
    S.sync_session()

    page = build_navigation()
    with st.sidebar:
        _render_sidebar(services, theme_key)

    C.mode_banner(services.use_mocks)
    page.run()


main()
