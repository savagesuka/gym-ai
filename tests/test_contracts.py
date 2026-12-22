import pytest
from agent_support import (
    ROOT,
    fixture_log,
    fixture_profile,
    load_json,
    make_services,
)

from gym_ai.schemas import (
    AdaptationResult,
    AgentReply,
    Exercise,
    Meal,
    NutritionPlan,
    PlanState,
    ProfileCalculations,
    ProgressSummary,
    UserProfile,
    WeekPlan,
    WorkoutDay,
    WorkoutLog,
)
from gym_ai.services import (
    get_profile,
    get_progress,
    reset_services,
    save_profile,
)


def test_all_data_v1_models_validate():
    exercises = load_json(ROOT / "data" / "exercises.json")
    assert len(exercises) == 161
    for item in exercises:
        Exercise.model_validate(item)

    meals = load_json(ROOT / "data" / "meals.json")["meals"]
    assert len(meals) == 30
    for item in meals:
        Meal.model_validate(item)

    for path in sorted((ROOT / "data" / "fixtures" / "profiles").glob("*.json")):
        UserProfile.model_validate(load_json(path))
    for path in sorted((ROOT / "data" / "fixtures" / "plans").glob("*.json")):
        WeekPlan.model_validate(load_json(path))
    for path in sorted((ROOT / "data" / "fixtures" / "logs").glob("*.json")):
        WorkoutLog.model_validate(load_json(path))
    for path in sorted((ROOT / "data" / "fixtures" / "states").glob("*.json")):
        PlanState.model_validate(load_json(path))


def test_mock_facade_flow_without_keys():
    svc = make_services(plan_name=None)
    profile = svc.get_profile("p01")
    assert profile is not None and profile.user_id == "p01"

    plans = svc.generate_plan_options("p01")
    assert [p.variant for p in plans] == ["conservative", "balanced", "intense"]
    assert all(isinstance(p, WeekPlan) and p.user_id == "p01" for p in plans)
    assert all(4 <= len(day.exercises) <= 8 for p in plans for day in p.days)

    svc.set_active_plan("p01", plans[1].plan_id)
    active = svc.get_active_plan("p01")
    assert active is not None and active.plan_id == plans[1].plan_id

    today = svc.get_today_workout("p01")
    assert isinstance(today, WorkoutDay) and today.day_index == 1
    assert 4 <= len(today.exercises) <= 8

    calcs = svc.calc_profile_preview(profile)
    assert isinstance(calcs, ProfileCalculations) and calcs.target_kcal > 0

    nutrition = svc.generate_nutrition_plan("p01")
    assert isinstance(nutrition, NutritionPlan) and len(nutrition.days) == 7

    svc.add_body_weight("p01", 71.5, "2026-12-01")
    svc.add_body_weight("p01", 71.0, "2026-12-08")
    progress = svc.get_progress("p01")
    assert isinstance(progress, ProgressSummary)
    assert [w.weight_kg for w in progress.weight_series] == [71.5, 71.0]
    assert "Тренировок: 0" in progress.summary

    reply = svc.ask_agent("p01", "привет")
    assert isinstance(reply, AgentReply) and reply.intent == "help"
    history = svc.get_chat_history("p01")
    assert len(history) == 2 and history[0]["role"] == "user" and history[1]["role"] == "assistant"


def test_submit_workout_adapts_and_persists_progression():
    svc = make_services()
    log = fixture_log("l01_all_top_rpe7")
    result = svc.submit_workout(log)
    assert isinstance(result, AdaptationResult)
    assert result.flags == []
    assert {c.change_type for c in result.changes} == {"increase_weight"}
    weights = {c.exercise_id: c.new_value for c in result.changes}
    assert weights["barbell_back_squat"] == 65.0
    assert weights["dumbbell_bench_press"] == 22.0

    plan = svc.get_active_plan("p01")
    day1 = next(d for d in plan.days if d.day_index == 1)
    squat = next(e for e in day1.exercises if e.exercise_id == "barbell_back_squat")
    assert squat.target_weight_kg == 65.0

    assert len(svc.get_history("p01")) == 1
    assert svc.get_last_adaptation("p01") is not None
    assert svc.get_today_workout("p01").day_index == 2
    progress = svc.get_progress("p01")
    assert progress.adherence["workouts_logged"] == 1
    assert progress.prs and progress.prs[0]["e1rm"] > 0


def test_module_level_facade_and_reset():
    svc = make_services(plan_name=None)
    reset_services(svc)
    try:
        assert get_profile("p01") is not None
        profile = fixture_profile("p01")
        profile.weight_kg = 71.0
        save_profile(profile)
        assert get_profile("p01").weight_kg == 71.0
        progress = get_progress("p01")
        assert isinstance(progress, ProgressSummary)
    finally:
        reset_services(None)


def test_invalid_plan_id_and_unknown_profile():
    svc = make_services(plan_name=None)
    with pytest.raises(ValueError):
        svc.generate_plan_options("no-such-user")
    with pytest.raises(ValueError):
        svc.set_active_plan("p01", "no-such-plan")
    reply = svc.ask_agent("no-such-user", "привет")
    assert reply.intent == "error"
