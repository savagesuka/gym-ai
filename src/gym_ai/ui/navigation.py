"""Навигация Streamlit (U-0): st.navigation / st.Page поверх файлов screens/*.py."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

PAGE_DEFS: tuple[tuple[str, str, str, str, str], ...] = (
    ("onboarding", "Онбординг", ":material/emoji_people:", "onboarding", "screens/onboarding.py"),
    ("program", "Программа", ":material/calendar_month:", "program", "screens/program.py"),
    ("workout", "Тренировка", ":material/fitness_center:", "workout", "screens/workout.py"),
    ("nutrition", "Питание", ":material/restaurant:", "nutrition", "screens/nutrition.py"),
    ("progress", "Прогресс", ":material/insights:", "progress", "screens/progress.py"),
    ("chat", "Чат", ":material/forum:", "chat", "screens/chat.py"),
)

SCREENS_DIR = Path(__file__).resolve().parent / "screens"


def page_path(key: str) -> str:
    for item_key, _title, _icon, _url, rel_path in PAGE_DEFS:
        if item_key == key:
            return rel_path
    raise KeyError(key)


def get_pages() -> dict[str, st.Page]:
    pages: dict[str, st.Page] = {}
    for key, title, icon, url_path, rel_path in PAGE_DEFS:
        pages[key] = st.Page(
            str(SCREENS_DIR / Path(rel_path).name),
            title=title,
            icon=icon,
            url_path=url_path,
            default=(key == "onboarding"),
        )
    return pages


def get_page(key: str) -> st.Page:
    return get_pages()[key]


def build_navigation() -> st.Page:
    pages = get_pages()
    return st.navigation([pages[key] for key, *_rest in PAGE_DEFS])
