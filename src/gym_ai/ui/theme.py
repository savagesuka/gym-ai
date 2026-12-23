"""Две темы оформления gym-ai: «Тема 1» (розовая с лавандой) и «Тема 2» (шалфей, аква, мята, лаванда).

Тема выбирается в сайдбаре или query-параметром ``?theme=theme1|theme2`` (старые
алиасы ``pink`` и ``burgundy`` поддерживаются) и применяется через CSS-переменные,
которые переопределяют компоненты Streamlit.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import streamlit as st

DEFAULT_THEME = "theme1"
THEME_ORDER = ("theme1", "theme2")
THEME_ALIASES = {
    "theme1": "theme1",
    "pink": "theme1",
    "theme2": "theme2",
    "burgundy": "theme2",
}
ASSETS_DIR = Path(__file__).resolve().parent / "assets"

# Шрифты как на референсе (Share Tech Mono): латиница, цифры и символы — Share Tech Mono,
# кириллица — Consolas (как в референсе на Windows) с фолбэком Roboto Mono на других ОС
# (в самом Share Tech Mono нет кириллических глифов).
FONT_IMPORT = (
    "@import url('https://fonts.googleapis.com/css2?family=Share+Tech+Mono"
    "&family=Roboto+Mono:wght@400;500;600;700&display=swap');"
)
FONT_STACK = "'Share Tech Mono', Consolas, 'Roboto Mono', ui-monospace, monospace"

_ICON_SVG: dict[str, str] = {
    "dumbbell": (
        '<rect x="-44" y="-7" width="88" height="14" rx="4" fill="{c}"/>'
        '<rect x="-56" y="-22" width="14" height="44" rx="4" fill="{c}"/>'
        '<rect x="-68" y="-30" width="10" height="60" rx="3" fill="{c}"/>'
        '<rect x="42" y="-22" width="14" height="44" rx="4" fill="{c}"/>'
        '<rect x="58" y="-30" width="10" height="60" rx="3" fill="{c}"/>'
    ),
    "kettlebell": (
        '<path d="M-14,-4 C-16,-32 16,-32 14,-4" fill="none" stroke="{c}" stroke-width="10" stroke-linecap="round"/>'
        '<circle cx="0" cy="14" r="27" fill="{c}"/>'
    ),
    "plate": (
        '<path fill-rule="evenodd" d="M-30,0 a30,30 0 1,0 60,0 a30,30 0 1,0 -60,0 Z '
        'M-9,0 a9,9 0 1,1 18,0 a9,9 0 1,1 -18,0 Z" fill="{c}"/>'
    ),
    "shaker": (
        '<rect x="-16" y="-8" width="32" height="50" rx="9" fill="{c}"/>'
        '<rect x="-12" y="-25" width="24" height="15" rx="4" fill="{c}"/>'
        '<rect x="-10" y="-34" width="20" height="11" rx="3" fill="{c}"/>'
    ),
    "stopwatch": (
        '<circle cx="0" cy="8" r="24" fill="{c}"/>'
        '<rect x="-5" y="-26" width="10" height="12" rx="2" fill="{c}"/>'
        '<rect x="-8" y="-34" width="16" height="8" rx="3" fill="{c}"/>'
        '<rect x="15" y="-19" width="8" height="12" rx="2" transform="rotate(40 19 -13)" fill="{c}"/>'
    ),
}


def _wallpaper_uri(specs: tuple[tuple[str, str, float, float, float, float, float], ...]) -> str:
    """Плитка-обои 480x480 с силуэтами спортивного инвентаря (data URI для CSS)."""
    from urllib.parse import quote

    parts: list[str] = []
    for icon, color, opacity, x, y, rotate, scale in specs:
        fragment = _ICON_SVG[icon].replace("{c}", color)
        parts.append(
            f'<g transform="translate({x} {y}) rotate({rotate}) scale({scale})" opacity="{opacity}">'
            f"{fragment}</g>"
        )
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="480" viewBox="0 0 480 480">'
        + "".join(parts)
        + "</svg>"
    )
    return f'url("data:image/svg+xml,{quote(svg, safe="")}")'


_WALLPAPER_MAIN_1 = (
    ("dumbbell", "#FF6FA8", 0.20, 84, 78, -24, 0.72),
    ("kettlebell", "#A583FF", 0.20, 322, 70, 10, 0.72),
    ("plate", "#FF8FBF", 0.26, 432, 172, 0, 0.55),
    ("shaker", "#4FC3A8", 0.19, 150, 242, -12, 0.8),
    ("stopwatch", "#A583FF", 0.17, 330, 246, 8, 0.7),
    ("dumbbell", "#FF9CC6", 0.24, 60, 400, 30, 0.5),
    ("kettlebell", "#FF8FBF", 0.20, 244, 420, -10, 0.55),
    ("plate", "#B9A2FF", 0.22, 438, 392, 0, 0.42),
)
_WALLPAPER_SIDE_1 = (
    ("dumbbell", "#FF6FA8", 0.18, 84, 78, -24, 0.72),
    ("kettlebell", "#A583FF", 0.18, 322, 70, 10, 0.72),
    ("plate", "#FF8FBF", 0.22, 432, 172, 0, 0.55),
    ("shaker", "#4FC3A8", 0.17, 150, 242, -12, 0.8),
    ("stopwatch", "#A583FF", 0.15, 330, 246, 8, 0.7),
    ("dumbbell", "#FF9CC6", 0.20, 60, 400, 30, 0.5),
    ("kettlebell", "#FF8FBF", 0.17, 244, 420, -10, 0.55),
    ("plate", "#B9A2FF", 0.19, 438, 392, 0, 0.42),
)
_WALLPAPER_MAIN_2 = (
    ("dumbbell", "#545C52", 0.09, 84, 78, -24, 0.72),
    ("kettlebell", "#4E8C7C", 0.16, 322, 70, 10, 0.72),
    ("plate", "#A898B4", 0.18, 432, 172, 0, 0.55),
    ("shaker", "#6FA9B4", 0.16, 150, 242, -12, 0.8),
    ("stopwatch", "#4E8C7C", 0.14, 330, 246, 8, 0.7),
    ("dumbbell", "#6FBF9F", 0.18, 60, 400, 30, 0.5),
    ("kettlebell", "#545C52", 0.10, 244, 420, -10, 0.55),
    ("plate", "#6FBF9F", 0.20, 438, 392, 0, 0.42),
)
_WALLPAPER_SIDE_2 = (
    ("dumbbell", "#BFEDEF", 0.10, 84, 78, -24, 0.72),
    ("kettlebell", "#98E2C6", 0.12, 322, 70, 10, 0.72),
    ("plate", "#C4B7CB", 0.12, 432, 172, 0, 0.55),
    ("shaker", "#BFEDEF", 0.10, 150, 242, -12, 0.8),
    ("stopwatch", "#98E2C6", 0.10, 330, 246, 8, 0.7),
    ("dumbbell", "#C4B7CB", 0.10, 60, 400, 30, 0.5),
    ("kettlebell", "#BFEDEF", 0.10, 244, 420, -10, 0.55),
    ("plate", "#98E2C6", 0.12, 438, 392, 0, 0.42),
)


@dataclass(frozen=True)
class Theme:
    key: str
    title: str
    tagline: str
    emoji: str
    page_icon: str
    hero_emoji: str
    logo_file: str
    icon_file: str
    fonts_import: str
    font_stack: str
    display_font_stack: str
    brand_font_stack: str
    display_weight: int | str
    display_spacing: str
    radius: str
    radius_sm: str
    hero_radius: str
    btn_radius: str
    badge_radius: str
    input_radius: str
    nav_radius: str
    icon_radius: str
    colors: dict[str, str]
    extra_css: str
    plotly_colors: tuple[str, ...]
    plotly_grid: str
    plotly_zero: str


_THEME1 = Theme(
    key="theme1",
    title="Тема 1",
    tagline="розовая и лавандовая",
    emoji="",
    page_icon="",
    hero_emoji="🌸",
    logo_file="logo_theme1.png",
    icon_file="icon_theme1.png",
    fonts_import=FONT_IMPORT,
    font_stack=FONT_STACK,
    display_font_stack=FONT_STACK,
    brand_font_stack=FONT_STACK,
    display_weight=400,
    display_spacing="0.01em",
    radius="22px",
    radius_sm="14px",
    hero_radius="26px",
    btn_radius="999px",
    badge_radius="999px",
    input_radius="14px",
    nav_radius="14px",
    icon_radius="50%",
    colors={
        "bg": "#FFF4F9",
        "bg_image": (
            "radial-gradient(circle at 6% -4%, rgba(255, 158, 200, 0.34), transparent 38%), "
            "radial-gradient(circle at 98% 4%, rgba(167, 139, 250, 0.18), transparent 36%), "
            "radial-gradient(circle at 52% 108%, rgba(255, 205, 228, 0.36), transparent 46%)"
        ),
        "bg_pattern": _wallpaper_uri(_WALLPAPER_MAIN_1),
        "bg_pattern_size": "480px 480px",
        "sidebar_pattern": _wallpaper_uri(_WALLPAPER_SIDE_1),
        "surface": "#FFFFFF",
        "surface_2": "#FFF1F7",
        "surface_3": "#FFE4EF",
        "text": "#4A2540",
        "text_2": "#98748D",
        "primary": "#FF5C9E",
        "primary_strong": "#E33F86",
        "primary_soft": "#FFE1EC",
        "on_primary": "#FFFFFF",
        "accent": "#9B7BFF",
        "accent_soft": "#EFEAFF",
        "accent_2": "#35B594",
        "badge_accent_text": "#6A4BE0",
        "border": "#FFD7E6",
        "border_strong": "#FFB1D0",
        "focus_ring": "rgba(255, 92, 158, 0.20)",
        "hero_bg": "linear-gradient(135deg, #FF86B9 0%, #FF5C9E 46%, #A583FF 100%)",
        "hero_pattern": (
            "radial-gradient(circle at 86% 18%, rgba(255,255,255,0.30), transparent 22%), "
            "radial-gradient(circle at 68% 96%, rgba(255,255,255,0.18), transparent 24%), "
            "radial-gradient(circle at 18% 120%, rgba(255,255,255,0.16), transparent 32%)"
        ),
        "hero_text": "#FFFFFF",
        "hero_muted": "rgba(255, 255, 255, 0.88)",
        "hero_accent": "#FFE6F1",
        "hero_chip_bg": "rgba(255, 255, 255, 0.20)",
        "hero_chip_border": "rgba(255, 255, 255, 0.28)",
        "hero_shadow": "0 18px 42px rgba(255, 92, 158, 0.26)",
        "sidebar_bg": "linear-gradient(180deg, rgba(255, 228, 240, 0.92) 0%, rgba(255, 242, 248, 0.92) 52%, rgba(255, 233, 244, 0.92) 100%)",
        "sidebar_text": "#4A2540",
        "sidebar_muted": "#A07897",
        "sidebar_border": "#FFD0E3",
        "sidebar_hover_bg": "rgba(255, 255, 255, 0.72)",
        "sidebar_active_bg": "linear-gradient(135deg, #FF86B9, #FF5C9E)",
        "sidebar_active_text": "#FFFFFF",
        "sidebar_active_shadow": "0 8px 18px rgba(255, 92, 158, 0.30)",
        "sidebar_card_bg": "rgba(255, 255, 255, 0.72)",
        "sidebar_card_border": "#FFD5E6",
        "sidebar_btn_bg": "rgba(255, 255, 255, 0.65)",
        "sidebar_btn_text": "#8A4C77",
        "sidebar_btn_border": "#FFC9DF",
        "sidebar_btn_hover_bg": "#FFFFFF",
        "sidebar_btn_hover_text": "#E33F86",
        "sidebar_btn_hover_border": "#FF9CC8",
        "btn_primary_bg": "linear-gradient(135deg, #FF7DB3 0%, #FF5C9E 55%, #F0478C 100%)",
        "btn_shadow": "0 10px 22px rgba(255, 92, 158, 0.28)",
        "shadow": "0 12px 30px rgba(255, 92, 158, 0.12)",
        "shadow_soft": "0 6px 18px rgba(255, 92, 158, 0.08)",
        "shadow_lg": "0 20px 46px rgba(255, 92, 158, 0.20)",
        "success": "#1E9C76",
        "success_soft": "#DDF7EE",
        "warning": "#C57A12",
        "warning_soft": "#FFF1D8",
        "danger": "#DE4458",
        "danger_soft": "#FFE3E8",
        "info": "#6C5CE7",
        "info_soft": "#ECE8FF",
        "bar_bg": "linear-gradient(90deg, #FF7DB3, #A583FF)",
        "slider_track": "linear-gradient(to right, rgba(255, 92, 158, 0.22) 0%, #FF5C9E 100%)",
        "exercise_index_bg": "#FFE1EC",
        "exercise_index_color": "#E33F86",
    },
    extra_css="""
.ga-hero::before {
  content: ""; position: absolute; width: 320px; height: 320px; right: -90px; top: -140px;
  border-radius: 50%; background: radial-gradient(circle, rgba(255,255,255,0.38), transparent 66%);
}
.ga-card { transition: box-shadow .18s ease, transform .18s ease; }
.ga-card.is-hover:hover { box-shadow: var(--ga-shadow-lg); transform: translateY(-2px); }
.ga-step.is-active { box-shadow: 0 8px 18px rgba(255, 92, 158, 0.20); }
""",
    plotly_colors=("#FF5C9E", "#9B7BFF", "#35B594", "#FFB454", "#FF8FBF", "#6EC3F5"),
    plotly_grid="rgba(255, 92, 158, 0.14)",
    plotly_zero="#E9BFD4",
)

_THEME2 = Theme(
    key="theme2",
    title="Тема 2",
    tagline="свежая палитра: шалфей, аква, мята и лаванда",
    emoji="",
    page_icon="",
    hero_emoji="🏋️",
    logo_file="logo_theme2.png",
    icon_file="icon_theme2.png",
    fonts_import=FONT_IMPORT,
    font_stack=FONT_STACK,
    display_font_stack=FONT_STACK,
    brand_font_stack=FONT_STACK,
    display_weight=400,
    display_spacing="0.01em",
    radius="16px",
    radius_sm="10px",
    hero_radius="18px",
    btn_radius="10px",
    badge_radius="8px",
    input_radius="10px",
    nav_radius="10px",
    icon_radius="8px",
    colors={
        "bg": "#F2F8F6",
        "bg_image": (
            "radial-gradient(circle at 6% -4%, rgba(152, 226, 198, 0.36), transparent 40%), "
            "radial-gradient(circle at 98% 4%, rgba(196, 183, 203, 0.28), transparent 38%), "
            "radial-gradient(circle at 52% 108%, rgba(191, 237, 239, 0.46), transparent 48%)"
        ),
        "bg_pattern": _wallpaper_uri(_WALLPAPER_MAIN_2),
        "bg_pattern_size": "480px 480px",
        "sidebar_pattern": _wallpaper_uri(_WALLPAPER_SIDE_2),
        "surface": "#FFFFFF",
        "surface_2": "#EAF4F1",
        "surface_3": "#DCEBE7",
        "text": "#2E3A35",
        "text_2": "#6F817B",
        "primary": "#545C52",
        "primary_strong": "#3E463E",
        "primary_soft": "#DCEBE4",
        "on_primary": "#F6FBF8",
        "accent": "#98E2C6",
        "accent_soft": "#E2F5EC",
        "accent_2": "#C4B7CB",
        "badge_accent_text": "#336453",
        "border": "#D2E4DF",
        "border_strong": "#BBC7CE",
        "focus_ring": "rgba(84, 92, 82, 0.18)",
        "hero_bg": "linear-gradient(135deg, #4D574F 0%, #4F7A72 44%, #7E9BA5 74%, #B3A6C0 100%)",
        "hero_pattern": (
            "linear-gradient(115deg, transparent 0 62%, rgba(191,237,239,0.14) 62% 62.6%, transparent 62.6% 100%), "
            "radial-gradient(circle at 87% 26%, rgba(152, 226, 198, 0.30), transparent 28%), "
            "radial-gradient(circle at 64% 112%, rgba(196, 183, 203, 0.24), transparent 36%)"
        ),
        "hero_text": "#F5FBF8",
        "hero_muted": "rgba(245, 251, 248, 0.82)",
        "hero_accent": "#BFEDEF",
        "hero_chip_bg": "rgba(191, 237, 239, 0.14)",
        "hero_chip_border": "rgba(191, 237, 239, 0.42)",
        "hero_shadow": "0 18px 40px rgba(46, 74, 66, 0.28)",
        "sidebar_bg": "linear-gradient(180deg, rgba(57, 68, 62, 0.94) 0%, rgba(70, 81, 74, 0.94) 55%, rgba(54, 63, 58, 0.94) 100%)",
        "sidebar_text": "#EEF6F2",
        "sidebar_muted": "#B7C9C2",
        "sidebar_border": "rgba(152, 226, 198, 0.22)",
        "sidebar_hover_bg": "rgba(191, 237, 239, 0.10)",
        "sidebar_active_bg": "linear-gradient(135deg, #BFEDEF 0%, #98E2C6 100%)",
        "sidebar_active_text": "#243029",
        "sidebar_active_shadow": "0 8px 20px rgba(0, 0, 0, 0.28)",
        "sidebar_card_bg": "rgba(255, 255, 255, 0.07)",
        "sidebar_card_border": "rgba(152, 226, 198, 0.24)",
        "sidebar_btn_bg": "rgba(255, 255, 255, 0.07)",
        "sidebar_btn_text": "#DCEBE4",
        "sidebar_btn_border": "rgba(152, 226, 198, 0.32)",
        "sidebar_btn_hover_bg": "rgba(191, 237, 239, 0.14)",
        "sidebar_btn_hover_text": "#F4FBF8",
        "sidebar_btn_hover_border": "rgba(191, 237, 239, 0.65)",
        "btn_primary_bg": "linear-gradient(135deg, #5E6A62 0%, #545C52 48%, #3F6F64 100%)",
        "btn_shadow": "0 10px 22px rgba(46, 66, 58, 0.26)",
        "shadow": "0 12px 30px rgba(58, 82, 74, 0.10)",
        "shadow_soft": "0 6px 18px rgba(58, 82, 74, 0.07)",
        "shadow_lg": "0 20px 46px rgba(58, 82, 74, 0.16)",
        "success": "#2E8A6A",
        "success_soft": "#DDF4EA",
        "warning": "#A9771F",
        "warning_soft": "#FAEFD8",
        "danger": "#B24A56",
        "danger_soft": "#F8E0E4",
        "info": "#4E7186",
        "info_soft": "#E2EEF3",
        "bar_bg": "linear-gradient(90deg, #545C52, #98E2C6)",
        "slider_track": "linear-gradient(to right, rgba(84, 92, 82, 0.20) 0%, #545C52 100%)",
        "exercise_index_bg": "#E2F5EC",
        "exercise_index_color": "#336453",
    },
    extra_css="""
.ga-hero { border-bottom: 3px solid var(--ga-accent); }
.ga-hero::before {
  content: ""; position: absolute; left: 22px; right: 22px; top: 12px; height: 1px;
  background: linear-gradient(90deg, transparent, rgba(191,237,239,.6), transparent);
}
.ga-hero::after { border: 1px solid rgba(191, 237, 239, 0.16); border-radius: 12px; margin: 8px; }
.ga-section-title { position: relative; padding-bottom: 6px; }
.ga-section-title::after {
  content: ""; position: absolute; left: 0; bottom: 0; width: 34px; height: 2px;
  background: var(--ga-accent); border-radius: 2px;
}
.ga-metric::before { width: 3px; background: var(--ga-accent); }
.ga-exercise-index { border: 1px solid rgba(152, 226, 198, 0.8); }
.ga-badge.is-accent { border: 1px solid rgba(152, 226, 198, 0.85); }
""",
    plotly_colors=("#545C52", "#98E2C6", "#C4B7CB", "#7FA3AE", "#BFEDEF", "#4E8C7C"),
    plotly_grid="rgba(84, 92, 82, 0.12)",
    plotly_zero="#C9DAD4",
)

THEMES: dict[str, Theme] = {_THEME1.key: _THEME1, _THEME2.key: _THEME2}


def asset_path(filename: str) -> str:
    return str(ASSETS_DIR / filename)


def canonical_theme_key(key: str | None) -> str:
    raw = str(key or "").strip().lower()
    return THEME_ALIASES.get(raw, DEFAULT_THEME)


def get_theme(key: str | None = None) -> Theme:
    return THEMES[canonical_theme_key(key)]


def resolve_theme_key() -> str:
    """Тема из query-параметра ``?theme=``, сессии или переменной окружения."""
    query_value: Any = None
    try:
        query_value = st.query_params.get("theme")
    except Exception:
        query_value = None
    if isinstance(query_value, list):
        query_value = query_value[0] if query_value else None
    candidate = str(query_value or st.session_state.get("theme") or os.getenv("GYM_UI_THEME") or DEFAULT_THEME)
    key = canonical_theme_key(candidate)
    st.session_state["theme"] = key
    return key


def active_theme() -> Theme:
    return get_theme(str(st.session_state.get("theme") or DEFAULT_THEME))


def set_theme(key: str) -> None:
    raw = str(key or "").strip().lower()
    if raw not in THEME_ALIASES:
        return
    canonical = THEME_ALIASES[raw]
    st.session_state["theme"] = canonical
    try:
        st.query_params["theme"] = canonical
    except Exception:
        pass


def _vars_css(theme: Theme) -> str:
    c = theme.colors
    lines = [":root, .stApp {"]
    for name, value in c.items():
        lines.append(f"  --ga-{name.replace('_', '-')}: {value};")
    lines.extend(
        [
            f"  --ga-font: {theme.font_stack};",
            f"  --ga-display: {theme.display_font_stack};",
            f"  --ga-brand-font: {theme.brand_font_stack};",
            f"  --ga-display-weight: {theme.display_weight};",
            f"  --ga-display-spacing: {theme.display_spacing};",
            f"  --ga-radius: {theme.radius};",
            f"  --ga-radius-sm: {theme.radius_sm};",
            f"  --ga-hero-radius: {theme.hero_radius};",
            f"  --ga-btn-radius: {theme.btn_radius};",
            f"  --ga-badge-radius: {theme.badge_radius};",
            f"  --ga-input-radius: {theme.input_radius};",
            f"  --ga-nav-radius: {theme.nav_radius};",
            f"  --ga-icon-radius: {theme.icon_radius};",
            "}",
        ]
    )
    return "\n".join(lines)


_SHARED_CSS = r"""
[data-testid="stAppViewContainer"] { background: transparent; }
.stApp {
  background-color: var(--ga-bg);
  background-image: var(--ga-bg-pattern), var(--ga-bg-image);
  background-repeat: repeat, no-repeat, no-repeat, no-repeat;
  background-attachment: fixed, fixed, fixed, fixed;
  background-size: var(--ga-bg-pattern-size), cover, cover, cover;
  color: var(--ga-text);
  font-family: var(--ga-font);
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stDecoration"] { display: none; }
#MainMenu, footer { visibility: hidden; }
[data-testid="stMainBlockContainer"] {
  max-width: 1180px;
  padding-top: 3rem;
  padding-bottom: 4.5rem;
}
.stApp [data-testid="stVerticalBlock"] { gap: 0.85rem; }

/* ---------- typography ---------- */
.stApp [data-testid="stMarkdownContainer"],
.stApp [data-testid="stMarkdownContainer"] p,
.stApp [data-testid="stMarkdownContainer"] li,
.stApp label,
.stApp input,
.stApp textarea,
.stApp button,
.stApp [data-testid="stWidgetLabel"] p {
  font-family: var(--ga-font) !important;
}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .ga-display { font-family: var(--ga-display) !important; }
.stApp h1, .stApp h2, .stApp h3, .stApp h4 { color: var(--ga-text); letter-spacing: var(--ga-display-spacing); }
.stApp p, .stApp li { color: var(--ga-text); }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--ga-text-2) !important; }
[data-testid="stWidgetLabel"] p { color: var(--ga-text) !important; font-weight: 700; font-size: 0.88rem; }
a { color: var(--ga-primary-strong); }
[data-testid="stIconMaterial"] { font-family: "Material Symbols Rounded" !important; }

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {
  background-color: transparent;
  background-image: var(--ga-sidebar-pattern), var(--ga-sidebar-bg);
  background-repeat: repeat, no-repeat;
  background-size: var(--ga-bg-pattern-size), cover;
  border-right: 1px solid var(--ga-sidebar-border);
}
[data-testid="stSidebar"] > div:first-child,
[data-testid="stSidebarContent"],
[data-testid="stSidebarHeader"] { background: transparent; }
[data-testid="stSidebarUserContent"] { padding-top: 0.6rem; }
[data-testid="stSidebarHeader"] { padding-top: 0.55rem; padding-bottom: 0.15rem; }
[data-testid="stSidebarLogo"] {
  height: 3.7rem !important;
  width: auto !important;
  max-height: none !important;
  max-width: 100% !important;
}
[data-testid="stLogo"] {
  height: 3.2rem !important;
  width: auto !important;
  max-height: none !important;
}
[data-testid="stSidebarNav"] { padding-top: 0.4rem; }
[data-testid="stSidebarNavItems"] { gap: 3px; }
[data-testid="stSidebarNavLinkContainer"] { padding: 0; }
[data-testid="stSidebarNavLink"] {
  border-radius: var(--ga-nav-radius);
  margin: 0 10px;
  padding: 9px 12px;
  color: var(--ga-sidebar-text) !important;
  font-weight: 700;
  transition: background .15s ease, color .15s ease, box-shadow .15s ease;
}
[data-testid="stSidebarNavLink"] * { color: inherit !important; }
[data-testid="stSidebarNavLink"]:hover { background: var(--ga-sidebar-hover-bg); }
[data-testid="stSidebarNavLink"][aria-current="page"],
[data-testid="stSidebarNavLink"][aria-current="page"]:hover {
  background: var(--ga-sidebar-active-bg);
  color: var(--ga-sidebar-active-text) !important;
  box-shadow: var(--ga-sidebar-active-shadow);
}
[data-testid="stSidebarNavSeparator"] { border-color: var(--ga-sidebar-border); }
[data-testid="stSidebar"] [data-testid="stButton"] button {
  background: var(--ga-sidebar-btn-bg) !important;
  color: var(--ga-sidebar-btn-text) !important;
  border: 1px solid var(--ga-sidebar-btn-border) !important;
  box-shadow: none !important;
  font-size: 0.84rem;
  padding: 0.45rem 0.7rem !important;
  min-height: 2.4rem;
  width: 100%;
}
[data-testid="stSidebar"] [data-testid="stButton"] button:hover {
  background: var(--ga-sidebar-btn-hover-bg) !important;
  color: var(--ga-sidebar-btn-hover-text) !important;
  border-color: var(--ga-sidebar-btn-hover-border) !important;
}
[data-testid="stSidebar"] [data-testid="stButton"] [data-testid="stBaseButton-primary"] {
  background: var(--ga-sidebar-active-bg) !important;
  background-image: var(--ga-sidebar-active-bg) !important;
  color: var(--ga-sidebar-active-text) !important;
  border: 1px solid transparent !important;
  box-shadow: var(--ga-sidebar-active-shadow) !important;
}
[data-testid="stSidebar"] [data-testid="stButton"] button p,
[data-testid="stSidebar"] [data-testid="stButton"] button div { color: inherit !important; font-weight: 800; }
[data-testid="stSidebarCollapseButton"] button { color: var(--ga-sidebar-text) !important; }
[data-testid="stExpandSidebarButton"] { color: var(--ga-sidebar-text); }

/* ---------- buttons (Streamlit 1.6x: React Aria, data-testid) ---------- */
[data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stDownloadButton"] button,
[data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primaryFormSubmit"] {
  border-radius: var(--ga-btn-radius) !important;
  font-weight: 800 !important;
  padding: 0.5rem 1.1rem !important;
  min-height: 2.55rem;
  transition: all .16s ease;
}
[data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stDownloadButton"] button {
  background: var(--ga-surface) !important;
  color: var(--ga-text) !important;
  border: 1px solid var(--ga-border-strong) !important;
  box-shadow: none !important;
}
[data-testid="stBaseButton-secondary"]:hover,
[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
[data-testid="stDownloadButton"] button:hover {
  background: var(--ga-primary-soft) !important;
  color: var(--ga-primary-strong) !important;
  border-color: var(--ga-primary) !important;
}
[data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primaryFormSubmit"] {
  background-color: var(--ga-primary) !important;
  background-image: var(--ga-btn-primary-bg) !important;
  color: var(--ga-on-primary) !important;
  border: 1px solid transparent !important;
  box-shadow: var(--ga-btn-shadow) !important;
}
[data-testid="stBaseButton-primary"]:hover,
[data-testid="stBaseButton-primaryFormSubmit"]:hover {
  color: var(--ga-on-primary) !important;
  filter: brightness(1.05);
  transform: translateY(-1px);
}
[data-testid^="stBaseButton-"] p,
[data-testid^="stBaseButton-"] [data-testid="stMarkdownContainer"] { color: inherit !important; }
[data-testid^="stBaseButton-"]:focus-visible { outline: 2px solid var(--ga-primary) !important; outline-offset: 2px; }

/* ---------- inputs ---------- */
[data-testid="stNumberInputContainer"],
[data-testid="stTextInputRootElement"],
[data-testid="stTextAreaRootElement"],
[data-testid="stDateInputField"],
[data-testid="stSelectbox"] [role="group"],
[data-testid="stMultiSelect"] [data-rac][role="group"] {
  background: var(--ga-surface) !important;
  border: 1px solid var(--ga-border) !important;
  border-radius: var(--ga-input-radius) !important;
  color: var(--ga-text) !important;
  box-shadow: none !important;
}
[data-testid="stNumberInputContainer"]:focus-within,
[data-testid="stTextInputRootElement"]:focus-within,
[data-testid="stTextAreaRootElement"]:focus-within,
[data-testid="stDateInputField"]:focus-within,
[data-testid="stSelectbox"] [role="group"]:focus-within,
[data-testid="stMultiSelect"] [data-rac][role="group"]:focus-within {
  border-color: var(--ga-primary) !important;
  box-shadow: 0 0 0 3px var(--ga-focus-ring) !important;
}
input[data-testid="stNumberInputField"],
input[data-testid="stTextInputField"],
[data-testid="stTextAreaRootElement"] textarea,
[data-testid="stSelectbox"] input,
[data-testid="stMultiSelect"] input,
[data-testid="stChatInput"] textarea,
[data-testid="stDateInput"] [role="spinbutton"] {
  background: transparent !important;
  color: var(--ga-text) !important;
  caret-color: var(--ga-primary);
  font-weight: 600;
}
.stApp input::placeholder, .stApp textarea::placeholder {
  color: var(--ga-text-2) !important;
  -webkit-text-fill-color: var(--ga-text-2) !important;
  opacity: 0.8;
}
[data-testid="stNumberInputStepDown"], [data-testid="stNumberInputStepUp"] {
  color: var(--ga-text-2) !important;
  background: transparent !important;
}
[data-testid="stNumberInputStepDown"]:hover, [data-testid="stNumberInputStepUp"]:hover { color: var(--ga-primary) !important; }
[data-testid="stSelectbox"] [role="group"] input { cursor: pointer; }
[data-testid="stSelectbox"] [role="group"] button { color: var(--ga-text-2) !important; background: transparent !important; }
[data-testid="stMultiSelect"] [data-tag] {
  background: var(--ga-primary-soft) !important;
  color: var(--ga-primary-strong) !important;
  border-radius: 999px !important;
  border: none !important;
}
[data-testid="stMultiSelect"] [data-tag] * { color: var(--ga-primary-strong) !important; }
[data-testid="stDateInputField"] { padding-left: 12px !important; padding-right: 12px !important; }
[data-testid="stForm"], .stForm {
  background: var(--ga-surface) !important;
  border: 1px solid var(--ga-border) !important;
  border-radius: var(--ga-radius) !important;
  padding: 1rem 1.1rem 1.1rem !important;
  box-shadow: var(--ga-shadow-soft);
}
[role="listbox"] { background: var(--ga-surface) !important; border-radius: var(--ga-radius-sm) !important; }
[role="option"] { color: var(--ga-text) !important; }
[role="option"][data-selected="true"], [role="option"]:hover, [role="option"][data-focused="true"] {
  background: var(--ga-primary-soft) !important;
  color: var(--ga-primary-strong) !important;
}

/* ---------- radio / checkbox / segmented ---------- */
[data-testid="stRadioGroup"] { gap: 8px !important; }
[data-testid="stRadioOption"] {
  background: var(--ga-surface) !important;
  border: 1px solid var(--ga-border) !important;
  border-radius: var(--ga-btn-radius) !important;
  padding: 8px 14px !important;
  color: var(--ga-text) !important;
  transition: all .15s ease;
  cursor: pointer;
}
[data-testid="stRadioOption"]:hover { border-color: var(--ga-border-strong) !important; background: var(--ga-surface-2) !important; }
[data-testid="stRadioOption"][data-selected="true"] {
  border-color: var(--ga-primary) !important;
  background: var(--ga-primary-soft) !important;
  color: var(--ga-primary-strong) !important;
}
[data-testid="stRadioOption"] p { color: inherit !important; font-weight: 700; }
[data-testid="stRadioOption"] > div > div:first-child { display: none !important; }

[data-testid="stCheckbox"] label { gap: 8px; align-items: center; }
[data-testid="stCheckbox"] label > div:first-of-type {
  width: 1.3rem !important;
  height: 1.3rem !important;
  min-width: 1.3rem !important;
  border-radius: 7px !important;
  background: var(--ga-surface) !important;
  border: 1.5px solid var(--ga-border-strong) !important;
  display: flex !important;
  align-items: center;
  justify-content: center;
}
[data-testid="stCheckbox"] label > div:first-of-type svg { width: 0.8rem; height: 0.65rem; }
[data-testid="stCheckbox"] label > div:first-of-type svg polyline { stroke: transparent !important; stroke-width: 1.8 !important; }
[data-testid="stCheckbox"][data-selected="true"] label > div:first-of-type {
  background: var(--ga-primary) !important;
  border-color: var(--ga-primary) !important;
}
[data-testid="stCheckbox"][data-selected="true"] label > div:first-of-type svg polyline { stroke: var(--ga-on-primary) !important; }

[data-testid="stButtonGroup"] [role="radiogroup"] { gap: 6px; flex-wrap: wrap; }
[data-testid="stButtonGroup"] button[data-variant="segmented_control"] {
  background: var(--ga-surface) !important;
  color: var(--ga-text) !important;
  border: 1px solid var(--ga-border) !important;
  border-radius: var(--ga-btn-radius) !important;
  font-weight: 700;
  padding: 0.4rem 0.9rem;
  min-height: 2.3rem;
  box-shadow: none !important;
  transition: all .15s ease;
}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"]:hover {
  border-color: var(--ga-primary) !important;
  color: var(--ga-primary-strong) !important;
}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][data-selected="true"],
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][aria-checked="true"] {
  background-color: var(--ga-primary) !important;
  background-image: var(--ga-btn-primary-bg) !important;
  color: var(--ga-on-primary) !important;
  border-color: transparent !important;
  box-shadow: var(--ga-shadow-soft) !important;
}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"] p { color: inherit !important; font-weight: 800; }

/* ---------- tabs ---------- */
[data-testid="stTabs"] [role="tablist"] {
  gap: 6px;
  border-bottom: 1px solid var(--ga-border);
  padding-bottom: 8px;
  flex-wrap: wrap;
}
[data-testid="stTabs"] [data-testid="stTab"] {
  cursor: pointer;
  padding: 7px 14px;
  border-radius: var(--ga-btn-radius);
  color: var(--ga-text-2);
  font-weight: 800;
  border: 1px solid transparent;
  background: transparent;
  transition: all .15s ease;
}
[data-testid="stTabs"] [data-testid="stTab"] p { color: inherit !important; font-weight: 800; }
[data-testid="stTabs"] [data-testid="stTab"]:hover { background: var(--ga-surface-2); color: var(--ga-text); }
[data-testid="stTabs"] [data-testid="stTab"][data-selected="true"],
[data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"] {
  background: var(--ga-primary-soft);
  color: var(--ga-primary-strong);
  border-color: var(--ga-border);
}
[data-testid="stTabs"] .react-aria-SelectionIndicator { display: none !important; }
[data-testid="stTabPanel"] { padding-top: 14px; }

/* ---------- expander / alerts / chat / slider / progress / plotly ---------- */
[data-testid="stExpander"] {
  background: var(--ga-surface) !important;
  border: 1px solid var(--ga-border) !important;
  border-radius: var(--ga-radius) !important;
  box-shadow: var(--ga-shadow-soft);
  overflow: hidden;
}
[data-testid="stExpander"] > details { background: transparent !important; border: none !important; }
[data-testid="stExpander"] > details > summary {
  background: var(--ga-surface-2) !important;
  padding: 10px 14px !important;
  font-weight: 800;
  color: var(--ga-text) !important;
}
[data-testid="stExpander"] > details > summary:hover { color: var(--ga-primary-strong) !important; }
[data-testid="stExpander"] > details > summary p,
[data-testid="stExpander"] > details > summary div { color: inherit !important; }
[data-testid="stExpanderDetails"] { padding: 12px 14px 14px !important; background: transparent !important; }
[data-testid="stAlert"] { border-radius: var(--ga-radius-sm) !important; border: 1px solid var(--ga-border) !important; }

[data-testid="stChatMessage"] {
  background: var(--ga-surface) !important;
  border: 1px solid var(--ga-border) !important;
  border-radius: var(--ga-radius) !important;
  padding: 14px 16px !important;
  box-shadow: var(--ga-shadow-soft);
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  background: var(--ga-primary-soft) !important;
  border-color: transparent !important;
  box-shadow: none;
}
[data-testid="stBottom"], [data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] {
  background: transparent !important;
}
[data-testid="stChatInput"] { background: transparent !important; }
[data-testid="stChatInput"] > div {
  background: var(--ga-surface) !important;
  border: 1px solid var(--ga-border-strong) !important;
  border-radius: var(--ga-radius) !important;
  box-shadow: var(--ga-shadow-soft) !important;
}
[data-testid="stChatInputSubmitButton"] {
  background-color: var(--ga-primary) !important;
  background-image: var(--ga-btn-primary-bg) !important;
  color: var(--ga-on-primary) !important;
  border-radius: 50% !important;
}
[data-testid="stChatInputSubmitButton"]:disabled { opacity: 0.45; }
[data-testid="stChatInputSubmitButton"] svg { fill: currentColor !important; }

[data-testid="stPlotlyChart"] {
  background: var(--ga-surface) !important;
  border: 1px solid var(--ga-border);
  border-radius: var(--ga-radius);
  padding: 6px 4px 0;
  box-shadow: var(--ga-shadow-soft);
}
[data-testid="stSlider"] [role="group"] > div > div:first-child { background-image: var(--ga-slider-track) !important; }
[data-testid="stSlider"] [role="group"] > div > div[style*="position: absolute"] { background: var(--ga-primary) !important; }
[data-testid="stSliderThumbValue"], [data-testid="stSliderThumbValue"] p { color: var(--ga-primary-strong) !important; font-weight: 800; }
[data-testid="stSliderTickBar"] p { color: var(--ga-text-2) !important; }
[data-testid="stProgressBarTrack"] { background: var(--ga-surface-3) !important; border-radius: 999px !important; }
[data-testid="stProgressBarTrack"] > div {
  background-color: var(--ga-primary) !important;
  background-image: var(--ga-bar-bg) !important;
  border-radius: 999px !important;
}

/* ---------- custom components ---------- */
.ga-stack { display: flex; flex-direction: column; gap: 12px; }
.ga-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.ga-row-between { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
.ga-muted { color: var(--ga-text-2); }
.ga-small { font-size: 0.85rem; }
.ga-nowrap { white-space: nowrap; }

.ga-hero {
  position: relative;
  overflow: hidden;
  border-radius: var(--ga-hero-radius);
  background: var(--ga-hero-bg);
  color: var(--ga-hero-text);
  padding: 26px 30px;
  box-shadow: var(--ga-hero-shadow);
}
.ga-hero::after {
  content: "";
  position: absolute;
  inset: 0;
  background-image: var(--ga-hero-pattern);
  pointer-events: none;
}
.ga-hero-inner { position: relative; z-index: 1; max-width: 88%; }
.ga-hero-eyebrow {
  font-size: 0.72rem;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  font-weight: 800;
  color: var(--ga-hero-accent);
  margin-bottom: 8px;
}
.ga-hero-title {
  font-family: var(--ga-display);
  font-weight: var(--ga-display-weight);
  font-size: clamp(1.55rem, 2.6vw, 2.15rem);
  line-height: 1.16;
  margin: 0 0 8px;
  color: var(--ga-hero-text) !important;
  letter-spacing: var(--ga-display-spacing);
}
.ga-hero-sub {
  color: var(--ga-hero-muted) !important;
  font-size: 0.97rem;
  line-height: 1.5;
  margin: 0;
  max-width: 64ch;
}
.ga-hero-emoji {
  position: absolute;
  right: 26px;
  top: 50%;
  transform: translateY(-50%);
  font-size: 4.2rem;
  line-height: 1;
  opacity: 0.92;
  filter: drop-shadow(0 8px 18px rgba(0, 0, 0, 0.18));
  z-index: 1;
  pointer-events: none;
}
.ga-hero-chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; position: relative; z-index: 1; }
.ga-hero-chip {
  background: var(--ga-hero-chip-bg);
  color: var(--ga-hero-text);
  border: 1px solid var(--ga-hero-chip-border);
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 700;
  backdrop-filter: blur(4px);
}

.ga-section { display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; margin: 6px 0 0; }
.ga-section-kicker { font-size: 0.72rem; letter-spacing: 0.14em; text-transform: uppercase; color: var(--ga-text-2); font-weight: 800; margin-bottom: 2px; }
.ga-section-title {
  font-family: var(--ga-display);
  font-weight: var(--ga-display-weight);
  font-size: 1.3rem;
  color: var(--ga-text);
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0;
  line-height: 1.25;
}
.ga-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 26px;
  height: 26px;
  padding: 0 8px;
  border-radius: 999px;
  background: var(--ga-primary-soft);
  color: var(--ga-primary-strong);
  font-size: 0.8rem;
  font-weight: 800;
  font-family: var(--ga-font);
}

.ga-card {
  background: var(--ga-surface);
  border: 1px solid var(--ga-border);
  border-radius: var(--ga-radius);
  box-shadow: var(--ga-shadow);
  padding: 18px 20px;
}
.ga-card.is-soft { background: var(--ga-surface-2); box-shadow: none; }
.ga-card.is-tight { padding: 14px 16px; }
.ga-card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.ga-card-title { font-family: var(--ga-display); font-size: 1.08rem; font-weight: var(--ga-display-weight); color: var(--ga-text); margin: 0; line-height: 1.3; }
.ga-card-sub { color: var(--ga-text-2); font-size: 0.86rem; margin-top: 3px; }

.ga-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
.ga-metrics.is-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.ga-metrics.is-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.ga-metric {
  background: var(--ga-surface);
  border: 1px solid var(--ga-border);
  border-radius: var(--ga-radius);
  padding: 14px 16px 14px 18px;
  box-shadow: var(--ga-shadow-soft);
  position: relative;
  overflow: hidden;
  min-width: 0;
}
.ga-metric::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--ga-primary); opacity: 0.9; }
.ga-metric.is-accent::before { background: var(--ga-accent); }
.ga-metric.is-success::before { background: var(--ga-success); }
.ga-metric.is-warning::before { background: var(--ga-warning); }
.ga-metric.is-danger::before { background: var(--ga-danger); }
.ga-metric-label { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.1em; font-weight: 800; color: var(--ga-text-2); display: flex; align-items: center; gap: 6px; }
.ga-metric-value { font-family: var(--ga-display); font-size: 1.4rem; font-weight: var(--ga-display-weight); color: var(--ga-text); line-height: 1.22; margin-top: 4px; overflow-wrap: anywhere; }
.ga-metric-hint { font-size: 0.78rem; color: var(--ga-text-2); margin-top: 3px; line-height: 1.35; }

.ga-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 11px;
  border-radius: var(--ga-badge-radius);
  font-size: 0.76rem;
  font-weight: 800;
  letter-spacing: 0.01em;
  background: var(--ga-primary-soft);
  color: var(--ga-primary-strong);
  border: 1px solid transparent;
  white-space: nowrap;
  line-height: 1.35;
}
.ga-badge.is-success { background: var(--ga-success-soft); color: var(--ga-success); }
.ga-badge.is-warning { background: var(--ga-warning-soft); color: var(--ga-warning); }
.ga-badge.is-danger { background: var(--ga-danger-soft); color: var(--ga-danger); }
.ga-badge.is-info { background: var(--ga-info-soft); color: var(--ga-info); }
.ga-badge.is-accent { background: var(--ga-accent-soft); color: var(--ga-badge-accent-text); }
.ga-badge.is-muted { background: var(--ga-surface-3); color: var(--ga-text-2); }
.ga-badge.is-outline { background: transparent; border-color: var(--ga-border-strong); color: var(--ga-text); }
.ga-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 600;
  background: var(--ga-surface-2);
  color: var(--ga-text);
  border: 1px solid var(--ga-border);
  white-space: nowrap;
}
.ga-chips { display: flex; flex-wrap: wrap; gap: 6px; }

.ga-empty {
  text-align: center;
  padding: 36px 24px;
  border: 1.5px dashed var(--ga-border-strong);
  border-radius: var(--ga-radius);
  background: var(--ga-surface);
}
.ga-empty-icon { font-size: 2.4rem; margin-bottom: 8px; line-height: 1; }
.ga-empty-title { font-family: var(--ga-display); font-weight: var(--ga-display-weight); font-size: 1.2rem; color: var(--ga-text); margin-bottom: 6px; }
.ga-empty-text { color: var(--ga-text-2); font-size: 0.92rem; max-width: 54ch; margin: 0 auto; line-height: 1.5; }

.ga-callout {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  padding: 13px 16px;
  border-radius: var(--ga-radius-sm);
  border: 1px solid var(--ga-border);
  border-left: 4px solid var(--ga-info);
  background: var(--ga-info-soft);
}
.ga-callout.is-danger { border-left-color: var(--ga-danger); background: var(--ga-danger-soft); }
.ga-callout.is-warning { border-left-color: var(--ga-warning); background: var(--ga-warning-soft); }
.ga-callout.is-success { border-left-color: var(--ga-success); background: var(--ga-success-soft); }
.ga-callout.is-info { border-left-color: var(--ga-info); background: var(--ga-info-soft); }
.ga-callout.is-accent { border-left-color: var(--ga-accent); background: var(--ga-accent-soft); }
.ga-callout-icon { font-size: 1.1rem; line-height: 1.35; }
.ga-callout-title { font-weight: 800; font-size: 0.92rem; color: var(--ga-text); margin-bottom: 2px; }
.ga-callout.is-danger .ga-callout-title { color: var(--ga-danger); }
.ga-callout.is-warning .ga-callout-title { color: var(--ga-warning); }
.ga-callout.is-success .ga-callout-title { color: var(--ga-success); }
.ga-callout.is-info .ga-callout-title { color: var(--ga-info); }
.ga-callout-text { font-size: 0.87rem; color: var(--ga-text-2); line-height: 1.48; white-space: pre-line; }

.ga-modebar {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px;
  border-radius: 999px;
  background: var(--ga-warning-soft);
  color: var(--ga-warning);
  font-size: 0.76rem;
  font-weight: 800;
  border: 1px solid var(--ga-border);
}
.ga-modebar.is-live { background: var(--ga-success-soft); color: var(--ga-success); }
.ga-modebar-dot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; }

.ga-change {
  display: flex;
  gap: 14px;
  align-items: flex-start;
  background: var(--ga-surface);
  border: 1px solid var(--ga-border);
  border-radius: var(--ga-radius);
  padding: 15px 17px;
  box-shadow: var(--ga-shadow-soft);
}
.ga-change-icon {
  flex: none;
  width: 42px;
  height: 42px;
  border-radius: var(--ga-radius-sm);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 1.25rem;
  background: var(--ga-primary-soft);
}
.ga-change.is-success .ga-change-icon { background: var(--ga-success-soft); }
.ga-change.is-warning .ga-change-icon { background: var(--ga-warning-soft); }
.ga-change.is-info .ga-change-icon { background: var(--ga-info-soft); }
.ga-change.is-accent .ga-change-icon { background: var(--ga-accent-soft); }
.ga-change.is-muted .ga-change-icon { background: var(--ga-surface-3); }
.ga-change-body { flex: 1; min-width: 0; }
.ga-change-top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 4px; }
.ga-change-name { font-weight: 800; color: var(--ga-text); font-size: 0.98rem; }
.ga-change-values { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-weight: 800; font-size: 0.95rem; color: var(--ga-text); margin: 3px 0; }
.ga-change-old { color: var(--ga-text-2); text-decoration: line-through; text-decoration-thickness: 1.5px; font-weight: 600; }
.ga-change-old.is-name { text-decoration: none; color: var(--ga-text); }
.ga-change-arrow { color: var(--ga-primary); font-weight: 800; }
.ga-change-new { color: var(--ga-primary-strong); }
.ga-change-reason { color: var(--ga-text-2); font-size: 0.86rem; line-height: 1.48; margin: 2px 0 0; }

.ga-exercise {
  background: var(--ga-surface);
  border: 1px solid var(--ga-border);
  border-radius: var(--ga-radius);
  padding: 15px 18px;
  box-shadow: var(--ga-shadow-soft);
}
.ga-exercise-top { display: flex; gap: 12px; align-items: flex-start; }
.ga-exercise-index {
  flex: none;
  width: 34px;
  height: 34px;
  border-radius: var(--ga-icon-radius);
  background: var(--ga-exercise-index-bg);
  color: var(--ga-exercise-index-color);
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: var(--ga-display);
  font-size: 0.95rem;
}
.ga-exercise-main { flex: 1; min-width: 0; }
.ga-exercise-name { font-family: var(--ga-display); font-weight: var(--ga-display-weight); font-size: 1.02rem; color: var(--ga-text); margin: 0 0 6px; line-height: 1.3; }
.ga-exercise-note { color: var(--ga-text-2); font-size: 0.84rem; margin-top: 8px; font-style: italic; line-height: 1.45; }

.ga-exercise-meta .ga-details { margin-top: 8px; }
.ga-details { margin-top: 10px; border-top: 1px dashed var(--ga-border); padding-top: 8px; }
.ga-details > summary { cursor: pointer; font-weight: 800; color: var(--ga-primary-strong); font-size: 0.85rem; list-style: none; display: flex; align-items: center; gap: 6px; }
.ga-details > summary::-webkit-details-marker { display: none; }
.ga-details > summary::before { content: "▸"; color: var(--ga-primary); transition: transform .15s ease; }
.ga-details[open] > summary::before { transform: rotate(90deg); }
.ga-details-body { margin-top: 8px; font-size: 0.85rem; color: var(--ga-text-2); line-height: 1.5; }
.ga-details-body strong { color: var(--ga-text); }
.ga-tech { margin: 6px 0; padding-left: 18px; }
.ga-tech li { margin-bottom: 3px; color: var(--ga-text-2); }
.ga-details-body p { color: var(--ga-text-2); font-size: 0.85rem; margin: 4px 0; }

.ga-table-wrap { border: 1px solid var(--ga-border); border-radius: var(--ga-radius); overflow-x: auto; background: var(--ga-surface); box-shadow: var(--ga-shadow-soft); }
.ga-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
.ga-table th {
  text-align: left;
  padding: 10px 14px;
  background: var(--ga-surface-2);
  color: var(--ga-text-2);
  font-size: 0.7rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  font-weight: 800;
  white-space: nowrap;
  border-bottom: 1px solid var(--ga-border);
}
.ga-table td { padding: 9px 14px; border-bottom: 1px solid var(--ga-border); color: var(--ga-text); vertical-align: middle; }
.ga-table tr:last-child td { border-bottom: none; }
.ga-table td.is-strong { font-weight: 800; }
.ga-table td.is-muted { color: var(--ga-text-2); }
.ga-table .is-num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.ga-table tr.is-highlight td { background: var(--ga-primary-soft); }

.ga-bars { display: flex; flex-direction: column; gap: 10px; }
.ga-bar-row { display: flex; flex-direction: column; gap: 4px; }
.ga-bar-head { display: flex; justify-content: space-between; gap: 10px; font-size: 0.84rem; font-weight: 700; color: var(--ga-text); }
.ga-bar-head span:last-child { color: var(--ga-text-2); font-weight: 600; font-variant-numeric: tabular-nums; }
.ga-bar { height: 10px; background: var(--ga-surface-3); border-radius: 999px; overflow: hidden; }
.ga-bar-fill { height: 100%; border-radius: 999px; background: var(--ga-bar-bg); min-width: 4px; }
.ga-bar-fill.is-protein_g { background: var(--ga-primary); }
.ga-bar-fill.is-fat_g { background: var(--ga-accent); }
.ga-bar-fill.is-carbs_g { background: var(--ga-accent-2); }
.ga-bar-fill.is-over { background: var(--ga-warning); }

.ga-meal {
  background: var(--ga-surface);
  border: 1px solid var(--ga-border);
  border-radius: var(--ga-radius);
  padding: 16px 18px;
  box-shadow: var(--ga-shadow-soft);
}
.ga-meal-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.ga-meal-title { font-family: var(--ga-display); font-weight: var(--ga-display-weight); font-size: 1.05rem; color: var(--ga-text); margin: 6px 0 0; line-height: 1.3; }
.ga-meal-kcal { text-align: right; flex: none; }
.ga-meal-kcal b { font-family: var(--ga-display); font-size: 1.25rem; color: var(--ga-primary-strong); display: block; line-height: 1.1; }
.ga-meal-kcal span { font-size: 0.68rem; color: var(--ga-text-2); text-transform: uppercase; letter-spacing: 0.08em; font-weight: 800; }
.ga-meal-macros { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0; }
.ga-meal-ing { font-size: 0.85rem; color: var(--ga-text-2); line-height: 1.5; }
.ga-meal-instr { font-size: 0.86rem; color: var(--ga-text); margin-top: 8px; line-height: 1.45; }

.ga-steps { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.ga-step {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px 5px 5px;
  border-radius: 999px;
  background: var(--ga-surface);
  border: 1px solid var(--ga-border);
  color: var(--ga-text-2);
  font-size: 0.78rem;
  font-weight: 700;
}
.ga-step-dot { width: 25px; height: 25px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; background: var(--ga-surface-3); color: var(--ga-text-2); font-size: 0.76rem; font-weight: 800; }
.ga-step.is-active { border-color: var(--ga-primary); color: var(--ga-primary-strong); background: var(--ga-primary-soft); }
.ga-step.is-active .ga-step-dot { background: var(--ga-primary); color: var(--ga-on-primary); }
.ga-step.is-done { color: var(--ga-success); border-color: var(--ga-success); }
.ga-step.is-done .ga-step-dot { background: var(--ga-success); color: #FFFFFF; }
.ga-step-line { flex: 1; min-width: 10px; height: 2px; background: var(--ga-border); border-radius: 2px; }

.ga-side-brand { display: flex; align-items: center; gap: 10px; padding: 2px 2px 0; }
.ga-side-title { font-family: var(--ga-brand-font); font-weight: 800; font-size: 1.15rem; color: var(--ga-sidebar-text); line-height: 1.1; }
.ga-side-sub { font-size: 0.68rem; color: var(--ga-sidebar-muted); letter-spacing: 0.1em; text-transform: uppercase; font-weight: 800; margin-top: 2px; }
.ga-side-label { font-size: 0.66rem; text-transform: uppercase; letter-spacing: 0.13em; font-weight: 800; color: var(--ga-sidebar-muted); margin-bottom: 2px; }
.ga-side-card { background: var(--ga-sidebar-card-bg); border: 1px solid var(--ga-sidebar-card-border); border-radius: var(--ga-radius-sm); padding: 11px 13px; }
.ga-side-user { display: flex; align-items: center; gap: 10px; }
.ga-side-avatar { width: 36px; height: 36px; border-radius: 50%; background: var(--ga-sidebar-active-bg); color: var(--ga-sidebar-active-text); display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 0.95rem; flex: none; }
.ga-side-name { font-weight: 800; color: var(--ga-sidebar-text); font-size: 0.9rem; line-height: 1.2; }
.ga-side-meta { font-size: 0.74rem; color: var(--ga-sidebar-muted); margin-top: 2px; line-height: 1.35; }
.ga-side-note { font-size: 0.74rem; color: var(--ga-sidebar-muted); line-height: 1.42; margin: 0; }

.ga-kv { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px 18px; }
.ga-kv-item { min-width: 0; }
.ga-kv-label { font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.1em; font-weight: 800; color: var(--ga-text-2); margin-bottom: 2px; }
.ga-kv-value { font-size: 0.92rem; font-weight: 700; color: var(--ga-text); line-height: 1.35; overflow-wrap: anywhere; }
.ga-list { margin: 6px 0 0; padding-left: 18px; }
.ga-list li { margin-bottom: 4px; line-height: 1.48; }
.ga-strike { text-decoration: line-through; color: var(--ga-text-2); }
.ga-divider { height: 1px; background: var(--ga-border); border: none; margin: 4px 0; }
.ga-actions { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; }
.ga-action-chip {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 7px 10px;
  border-radius: var(--ga-radius-sm);
  background: var(--ga-surface-2);
  border: 1px solid var(--ga-border);
  font-size: 0.82rem;
  color: var(--ga-text);
  line-height: 1.4;
}
.ga-source { padding: 8px 0; border-bottom: 1px dashed var(--ga-border); }
.ga-source:last-child { border-bottom: none; }
.ga-source-title { font-weight: 800; font-size: 0.86rem; color: var(--ga-text); }
.ga-source-text { font-size: 0.8rem; color: var(--ga-text-2); line-height: 1.45; margin-top: 2px; }

/* ---------- responsive ---------- */
@media (max-width: 900px) {
  .ga-metrics.is-4, .ga-metrics.is-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  [data-testid="stMainBlockContainer"] { padding-top: 3rem; padding-left: 1rem; padding-right: 1rem; }
  .ga-hero { padding: 20px 18px; }
  .ga-hero-inner { max-width: 100%; }
  .ga-hero-emoji { display: none; }
  .ga-metrics { grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); }
  .ga-change { padding: 13px 14px; }
}
@media (prefers-reduced-motion: reduce) {
  * { transition: none !important; animation: none !important; }
}
"""


def build_css(theme: Theme) -> str:
    return "\n".join([theme.fonts_import, _vars_css(theme), _SHARED_CSS, theme.extra_css])


def apply_theme(theme: Theme) -> None:
    st.html(f"<style>{build_css(theme)}</style>")
