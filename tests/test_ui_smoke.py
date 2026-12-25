from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gym_ai.storage import SqliteStore  # noqa: E402
from scripts.seed_demo import seed_demo  # noqa: E402

APP_PATH = ROOT / "src" / "gym_ai" / "ui" / "app.py"
SCREENS = {
    "onboarding": "screens/onboarding.py",
    "program": "screens/program.py",
    "workout": "screens/workout.py",
    "nutrition": "screens/nutrition.py",
    "progress": "screens/progress.py",
    "chat": "screens/chat.py",
}


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    db = tmp_path / "app.db"
    monkeypatch.setenv("GYM_DB_PATH", str(db))
    monkeypatch.setenv("USE_MOCKS", "1")
    monkeypatch.setenv("GYM_UI_THEME", "theme1")
    monkeypatch.delenv("INDEX_DIR", raising=False)
    return db


@pytest.fixture()
def seeded_env(app_env):
    seed_demo(app_env, reset=True)
    return app_env


def _start_app(timeout: float = 120.0):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP_PATH), default_timeout=timeout)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _open(at, page_key: str):
    at.switch_page(SCREENS[page_key])
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _button_keys(at) -> set[str]:
    return {str(b.key) for b in at.button if b.key is not None}


def _click_label(at, text: str) -> None:
    for button in at.button:
        if text in str(button.label):
            button.click()
            return
    raise AssertionError(f"Кнопка с текстом {text!r} не найдена")


def test_all_pages_render_without_errors(seeded_env):
    at = _start_app()
    assert "profile_edit" in _button_keys(at)

    _open(at, "program")
    assert "program_regenerate" in _button_keys(at)
    assert "program_to_workout" in _button_keys(at)

    _open(at, "workout")
    keys = _button_keys(at)
    assert "wk_submit" in keys
    assert any(key.startswith("add|") for key in keys)
    slider_keys = {str(s.key) for s in at.slider}
    assert {"wk_sleep", "wk_soreness", "wk_energy", "wk_stress"} <= slider_keys

    _open(at, "nutrition")
    assert any(key.startswith("swap|") for key in _button_keys(at))
    assert "nutrition_change_goal" in _button_keys(at)

    _open(at, "progress")
    assert any("Сохранить вес" in str(b.label) for b in at.button)

    _open(at, "chat")
    assert "chat_suggest_0" in _button_keys(at)

    _open(at, "onboarding")
    assert "profile_edit" in _button_keys(at)


def test_theme_switcher_toggles_design(seeded_env):
    at = _start_app()
    assert at.session_state["theme"] == "theme1"
    at.sidebar.button(key="theme_btn_theme2").click().run()
    assert not at.exception
    assert at.session_state["theme"] == "theme2"
    at.sidebar.button(key="theme_btn_theme1").click().run()
    assert not at.exception
    assert at.session_state["theme"] == "theme1"


def test_onboarding_wizard_saves_profile_and_generates_plan(app_env):
    at = _start_app()
    assert "ob_next" in _button_keys(at)

    at.text_input(key="ob_name").set_value("Тест")
    at.number_input(key="ob_age").set_value(30)
    at.button(key="ob_next").click().run()
    assert not at.exception
    assert at.session_state["ob_step"] == 1

    at.multiselect(key="ob_equipment").set_value([])
    at.button(key="ob_next").click().run()
    assert not at.exception
    assert at.session_state["ob_step"] == 1
    at.button(key="ob_preset_gym").click().run()
    assert not at.exception
    assert at.session_state["ob_equipment"] == [
        "barbell",
        "dumbbell",
        "machine",
        "cable",
        "bodyweight",
        "kettlebell",
        "bands",
        "pullup_bar",
        "bench",
    ]
    at.button(key="ob_next").click().run()
    assert not at.exception
    assert at.session_state["ob_step"] == 2

    at.button(key="ob_next").click().run()
    assert at.session_state["ob_step"] == 3
    at.button(key="ob_next").click().run()
    assert at.session_state["ob_step"] == 4

    at.button(key="ob_save").click().run()
    assert not at.exception
    assert "Профиль сохранён" in [t.value for t in at.toast]
    assert at.session_state["profile_complete"] is True
    stored = SqliteStore(app_env).repo.get_profile("demo")
    assert stored is not None and stored.name == "Тест" and stored.age == 30

    # после сохранения онбординг сам открывает «Программу»; AppTest не запоминает
    # серверный st.switch_page между запусками, поэтому переключаем страницу явно
    at.switch_page(SCREENS["program"])
    at.run()
    assert not at.exception
    assert "program_generate" in _button_keys(at)
    at.button(key="program_generate").click().run()
    assert not at.exception
    options = at.session_state["plan_options"]
    assert options is not None and len(options) == 3
    choose_keys = sorted(key for key in _button_keys(at) if key.startswith("choose_"))
    assert len(choose_keys) == 3
    at.button(key=choose_keys[1]).click().run()
    assert not at.exception
    assert at.session_state["plan_options"] is None
    assert "wk_submit" in _button_keys(at)


def test_workout_validation_submit_and_adaptation(seeded_env):
    store = SqliteStore(seeded_env)
    at = _start_app()
    _open(at, "workout")
    assert at.expander  # упражнения и история отрисованы

    at.number_input(key="w|barbell_back_squat|0|reps").set_value(0)
    at.button(key="wk_submit").click().run()
    assert not at.exception
    assert "adapt_ok" not in _button_keys(at)
    assert len(store.repo.list_workout_logs("demo")) == 9

    at.number_input(key="w|barbell_back_squat|0|reps").set_value(8)
    for selectbox in at.selectbox:
        if str(selectbox.key).endswith("|rpe"):
            selectbox.set_value("7.5")
    at.slider(key="wk_sleep").set_value(4)
    at.slider(key="wk_energy").set_value(4)
    at.slider(key="wk_soreness").set_value(2)
    at.button(key="wk_submit").click().run()
    assert not at.exception
    assert "adapt_ok" in _button_keys(at)
    assert at.session_state["pending_adaptation"] is not None
    assert len(store.repo.list_workout_logs("demo")) == 10

    at.button(key="adapt_ok").click().run()
    assert not at.exception
    assert at.session_state["pending_adaptation"] is None
    assert "wk_submit" in _button_keys(at)
    assert any("История · 10" in str(tab.label) for tab in at.tabs)
    plan = store.repo.get_plan(store.repo.get_active_plan_id("demo"))
    assert plan is not None
    day1 = next(d for d in plan.days if d.day_index == 1)
    squat = next(e for e in day1.exercises if e.exercise_id == "barbell_back_squat")
    assert squat.target_weight_kg == 75.0


def test_nutrition_swap_and_goal_change(seeded_env):
    store = SqliteStore(seeded_env)
    at = _start_app()
    _open(at, "nutrition")

    before = store.repo.get_nutrition_plan("demo")
    assert before is not None
    swap_buttons = [b for b in at.button if str(b.key).startswith("swap|")]
    assert swap_buttons
    day_index, meal_index = (int(x) for x in str(swap_buttons[0].key).split("|")[1:3])
    day_pos = next(i for i, d in enumerate(before.days) if d.day_index == day_index)
    old_meal = before.days[day_pos].meals[meal_index].name
    swap_buttons[0].click().run()
    assert not at.exception
    after = store.repo.get_nutrition_plan("demo")
    assert after.days[day_pos].meals[meal_index].name != old_meal

    at.selectbox(key="nutrition_goal_cut").set_value("maintain")
    at.button(key="nutrition_change_goal").click().run()
    assert not at.exception
    profile = store.repo.get_profile("demo")
    assert profile is not None and profile.goal == "maintain"
    new_plan = store.repo.get_nutrition_plan("demo")
    assert new_plan is not None and new_plan.goal == "maintain"
    assert at.session_state["needs_replan"] is True


def test_progress_add_body_weight(seeded_env):
    store = SqliteStore(seeded_env)
    at = _start_app()
    _open(at, "progress")
    before = store.repo.list_body_weights("demo")
    assert len(before) == 4

    at.number_input(key="bw_weight").set_value(70.1)
    _click_label(at, "Сохранить вес")
    at.run()
    assert not at.exception
    after = store.repo.list_body_weights("demo")
    assert len(after) == 5
    assert after[-1].weight_kg == 70.1


def test_chat_suggestion_actions_and_retry(seeded_env):
    store = SqliteStore(seeded_env)
    at = _start_app()
    _open(at, "chat")
    assert len(store.repo.list_chat_messages("demo")) == 6

    at.button(key="chat_suggest_0").click().run()
    assert not at.exception
    history = store.repo.list_chat_messages("demo")
    assert len(history) == 8
    assert history[-1]["role"] == "assistant"
    assert "Приседания" in history[-1]["content"]
    plan_id = store.repo.get_active_plan_id("demo")
    plan = store.repo.get_plan(plan_id)
    assert plan is not None
    assert all(
        pe.exercise_id != "barbell_back_squat"
        for day in plan.days
        for pe in day.exercises
    )

    at.chat_input[0].set_value("Какой у меня прогресс?").run()
    assert not at.exception
    history = store.repo.list_chat_messages("demo")
    assert len(history) == 10
    assert "Тренировок" in history[-1]["content"]

    at.session_state["chat_failed"] = "тестовый сбой"
    at.run()
    assert not at.exception
    assert "chat_retry" in _button_keys(at)
    at.button(key="chat_retry").click().run()
    assert not at.exception
    assert at.session_state["chat_failed"] is None
    assert len(store.repo.list_chat_messages("demo")) == 12


def test_real_mode_error_has_mock_fallback(app_env, tmp_path, monkeypatch):
    monkeypatch.setenv("USE_MOCKS", "0")
    monkeypatch.setenv("INDEX_DIR", str(tmp_path / "missing_index"))
    at = _start_app()
    assert "fallback_mock" in _button_keys(at)
    at.button(key="fallback_mock").click().run()
    assert not at.exception
    assert at.session_state["force_mocks"] is True
    assert "ob_next" in _button_keys(at)


def test_account_switch_and_chat_delete(seeded_env):
    store = SqliteStore(seeded_env)
    at = _start_app()
    at.text_input(key="account_name").input("Лена")
    at.button(key="account_create").click().run()
    assert not at.exception
    assert at.session_state["user_id"] == "Лена"
    assert not at.session_state["profile_complete"]
    assert "Лена" in SqliteStore(seeded_env).repo.list_accounts()
    with pytest.raises(ValueError):
        store.repo.create_account(" лЕНА ")
    store.chat_history["Лена"] = [{"role": "user", "content": "Привет"}]
    at.session_state["chat_failed"] = "черновик"
    at.selectbox(key="account_picker").select("demo").run()
    assert at.session_state["user_id"] == "demo"
    assert not at.session_state["chat_failed"]
    _open(at, "chat")
    assert store.chat_history.get("demo")
    at.button(key="chat_delete").click().run()
    assert not at.exception
    assert not store.chat_history.get("demo")
    assert store.chat_history.get("Лена")[0]["content"] == "Привет"
    assert store.profiles.get("demo")


def test_full_profile_survives_new_session(app_env):
    at = _start_app()
    at.text_input(key="account_name").set_value("tester")
    at.button(key="account_create").click().run()
    assert at.session_state["user_id"] == "tester"

    def advance():
        step = at.session_state["ob_step"]
        at.button(key="ob_save" if step == 4 else "ob_next").click().run()
        assert not at.exception
        if step == 4:
            assert "Профиль сохранён" in [t.value for t in at.toast]
        else:
            assert at.session_state["ob_step"] == step + 1

    at.text_input(key="ob_name").set_value("Иван")
    at.radio(key="ob_sex").set_value("male")
    at.number_input(key="ob_age").set_value(34)
    at.number_input(key="ob_height_cm").set_value(181.0)
    at.number_input(key="ob_weight_kg").set_value(78.5)
    advance()
    at.radio(key="ob_goal").set_value("bulk").run()
    at.selectbox(key="ob_experience").set_value("advanced")
    at.slider(key="ob_days_per_week").set_value(4)
    at.radio(key="ob_training_place").set_value("home")
    at.multiselect(key="ob_equipment").set_value(["bands", "bodyweight"])
    advance()
    at.multiselect(key="ob_injuries").set_value(["боль в колене"]).run()
    at.text_input(key="ob_injuries_custom").set_value("стопа")
    at.text_area(key="ob_medical_notes").set_value("заметка 1\nзаметка 2")
    at.slider(key="ob_sleep_hours").set_value(8.5)
    at.number_input(key="ob_steps_per_day").set_value(9500)
    at.selectbox(key="ob_activity_level").set_value("moderate")
    advance()
    at.multiselect(key="ob_dietary").set_value(["vegetarian", "lactose_free"]).run()
    at.text_input(key="ob_disliked_products").set_value("лук, рис")
    advance()
    at.button(key="ob_back").click().run()
    assert at.multiselect(key="ob_dietary").value == ["vegetarian", "lactose_free"]
    advance()
    advance()

    expected = {
        "user_id": "tester", "name": "Иван", "sex": "male", "age": 34,
        "height_cm": 181.0, "weight_kg": 78.5, "goal": "bulk", "experience": "advanced",
        "days_per_week": 4, "training_place": "home", "equipment": ["bands", "bodyweight"],
        "injuries": ["боль в колене", "стопа"], "medical_notes": ["заметка 1", "заметка 2"],
        "sleep_hours": 8.5, "steps_per_day": 9500, "activity_level": "moderate",
        "dietary": ["vegetarian", "lactose_free"], "disliked_products": ["лук", "рис"],
    }
    stored = SqliteStore(app_env).repo.get_profile("tester")
    assert stored is not None
    assert stored.model_dump(exclude={"updated_at"}) == expected

    at = _start_app()
    at.selectbox(key="account_picker").select("tester").run()
    at.button(key="profile_edit").click().run()
    assert at.text_input(key="ob_name").value == "Иван"
    at.text_input(key="ob_name").set_value("Ваня")
    advance()
    assert at.multiselect(key="ob_equipment").value == expected["equipment"]
    advance()
    assert at.multiselect(key="ob_injuries").value == expected["injuries"]
    advance()
    assert at.multiselect(key="ob_dietary").value == expected["dietary"]
    assert at.text_input(key="ob_disliked_products").value == "лук, рис"
    advance()
    advance()
    edited = SqliteStore(app_env).repo.get_profile("tester")
    assert edited is not None
    assert edited.model_dump(exclude={"updated_at"}) == {**expected, "name": "Ваня"}
