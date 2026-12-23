from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gym_ai.llm.client import MockLLM  # noqa: E402
from gym_ai.local_retrieval import LocalRetrieval  # noqa: E402
from gym_ai.schemas import (  # noqa: E402
    AdaptationResult,
    BodyWeightEntry,
    NutritionPlan,
    PlanState,
    UserProfile,
    WeekPlan,
    WorkoutDay,
    WorkoutLog,
)
from gym_ai.services import GymServices  # noqa: E402
from gym_ai.storage import Repository, SqliteStore, default_db_path, init_db  # noqa: E402
from gym_ai.storage.db import connect  # noqa: E402
from scripts.seed_demo import seed_demo  # noqa: E402

FIXTURES = ROOT / "data" / "fixtures"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _profile(pid: str = "p01") -> UserProfile:
    return UserProfile.model_validate(_load(FIXTURES / "profiles" / f"{pid}.json"))


def _plan() -> WeekPlan:
    return WeekPlan.model_validate(_load(FIXTURES / "plans" / "pl_p01_balanced.json"))


def _log() -> WorkoutLog:
    return WorkoutLog.model_validate(_load(FIXTURES / "logs" / "l01_all_top_rpe7.json"))


def _make_services(db_path: Path) -> GymServices:
    return GymServices(
        use_mocks=True,
        llm=MockLLM(),
        retrieval=LocalRetrieval(
            exercises_path=ROOT / "data" / "seed" / "exercises.json",
            kb_dir=ROOT / "data" / "seed" / "kb",
        ),
        store=SqliteStore(db_path),
    )


def test_default_db_path_from_env(tmp_path, monkeypatch):
    custom = tmp_path / "custom.db"
    monkeypatch.setenv("GYM_DB_PATH", str(custom))
    assert default_db_path() == custom

    monkeypatch.delenv("GYM_DB_PATH", raising=False)
    assert default_db_path() == ROOT / "data" / "app.db"


def test_init_db_idempotent_and_creates_schema(tmp_path):
    db = tmp_path / "app.db"
    assert init_db(db) == db
    init_db(db)

    conn = connect(db)
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    finally:
        conn.close()
    expected = {
        "profiles",
        "plans",
        "plan_options",
        "active_plans",
        "plan_states",
        "workout_logs",
        "adaptation_results",
        "nutrition_plans",
        "chat_messages",
        "body_weights",
    }
    assert expected <= tables


def test_repository_crud_roundtrip(tmp_path):
    repo = Repository(tmp_path / "repo.db")
    profile = _profile()
    plan = _plan()
    state = PlanState(plan_id=plan.plan_id, user_id=profile.user_id, last_log_at="2026-12-01")

    repo.save_profile(profile)
    repo.save_profile(profile)
    loaded_profile = repo.get_profile("p01")
    assert loaded_profile is not None and loaded_profile.name == profile.name
    assert [p.user_id for p in repo.list_profiles()] == ["p01"]
    assert repo.get_profile("missing") is None

    repo.save_plan(plan)
    loaded_plan = repo.get_plan(plan.plan_id)
    assert loaded_plan is not None and loaded_plan.plan_id == plan.plan_id
    assert len(loaded_plan.days) == len(plan.days)
    assert [p.plan_id for p in repo.list_plans("p01")] == [plan.plan_id]
    assert repo.list_plans("other") == []

    repo.set_plan_options("p01", ["a", "b"])
    assert repo.get_plan_options("p01") == ["a", "b"]
    assert repo.get_plan_options("nobody") == []

    repo.set_active_plan("p01", plan.plan_id)
    assert repo.get_active_plan_id("p01") == plan.plan_id
    assert repo.get_active_plan_id("nobody") is None

    repo.save_plan_state(state)
    loaded_state = repo.get_plan_state(plan.plan_id)
    assert loaded_state is not None and loaded_state.last_log_at == "2026-12-01"

    repo.set_plan_options("p01", [])
    assert repo.get_plan_options("p01") == []
    repo.delete_active_plan("p01")
    assert repo.get_active_plan_id("p01") is None
    repo.delete_plan(plan.plan_id)
    assert repo.get_plan(plan.plan_id) is None
    repo.delete_profile("p01")
    assert repo.list_profiles() == []


def test_sqlite_store_matches_inmemory_interface(tmp_path):
    store = SqliteStore(tmp_path / "store.db")
    profile = _profile()
    plan = _plan()
    state = PlanState(plan_id=plan.plan_id, user_id="p01")
    log = _log()
    adaptation = AdaptationResult(next_day=WorkoutDay(day_index=1, title="День 1"), summary="Готово")
    nutrition = NutritionPlan(
        user_id="p01",
        goal="cut",
        bmr=1500.0,
        tdee=2000.0,
        calories=1700.0,
        protein_g=130.0,
        fat_g=60.0,
        carbs_g=160.0,
    )

    store.profiles[profile.user_id] = profile
    assert "p01" in store.profiles
    assert len(store.profiles) == 1
    assert list(store.profiles) == ["p01"]
    assert store.profiles.get("nope") is None
    assert store.profiles.keys() == ["p01"]
    assert [p.name for p in store.profiles.values()] == [profile.name]

    store.plans[plan.plan_id] = plan
    store.plan_options["p01"] = ["plan-a", "plan-b"]
    store.active_plans["p01"] = plan.plan_id
    store.plan_states[plan.plan_id] = state
    store.nutrition_plans["p01"] = nutrition
    store.logs.append(log)
    store.adaptations.setdefault("p01", []).append(adaptation)
    store.chat_history.setdefault("p01", []).append({"role": "user", "content": "привет"})
    store.chat_history.setdefault("p01", []).append({"role": "assistant", "content": "ответ"})
    weights = [BodyWeightEntry(date="2026-12-01", weight_kg=71.0), BodyWeightEntry(date="2026-12-08", weight_kg=70.5)]
    entries = store.body_weights.setdefault("p01", [])
    entries.extend(weights)
    store.body_weights["p01"] = entries

    assert store.active_plans.get("p01") == plan.plan_id
    assert store.active_plans.get("nobody", "") == ""
    assert store.plan_options.get("p01") == ["plan-a", "plan-b"]
    assert len(store.logs) == 1 and [x.log_id for x in store.logs] == [log.log_id]
    assert [a.summary for a in store.adaptations.get("p01")] == ["Готово"]
    assert [m["role"] for m in store.chat_history.get("p01")] == ["user", "assistant"]
    assert [w.weight_kg for w in store.body_weights.get("p01")] == [71.0, 70.5]
    assert [n.user_id for n in store.nutrition_plans.values()] == ["p01"]

    reopened = SqliteStore(tmp_path / "store.db")
    assert reopened.profiles["p01"].name == profile.name
    assert reopened.plans[plan.plan_id].plan_id == plan.plan_id
    assert reopened.plan_states[plan.plan_id].user_id == "p01"
    assert reopened.logs[0].log_id == log.log_id
    assert reopened.active_plans["p01"] == plan.plan_id
    assert reopened.nutrition_plans["p01"].calories == 1700.0
    assert reopened.body_weights["p01"][1].weight_kg == 70.5
    assert reopened.chat_history["p01"][0]["content"] == "привет"

    del reopened.profiles["p01"]
    assert len(reopened.profiles) == 0
    second_log = _log().model_copy(update={"log_id": "l02-second"})
    reopened.logs.append(second_log)
    assert len(reopened.logs) == 2
    assert [item.log_id for item in reopened.logs] == [log.log_id, "l02-second"]
    reopened.clear_user("p01")
    assert reopened.profiles.get("p01") is None
    assert reopened.active_plans.get("p01") is None
    assert len(reopened.logs) == 0
    assert len(reopened.body_weights.get("p01", [])) == 0


def test_services_persist_across_restart(tmp_path):
    db = tmp_path / "app.db"
    svc = _make_services(db)
    svc.save_profile(_profile())
    plan = _plan()
    svc.register_plan(plan)
    svc.set_active_plan(plan.user_id, plan.plan_id)

    result = svc.submit_workout(_log())
    assert result.changes
    svc.add_body_weight("p01", 71.5, "2026-12-01")
    svc.add_body_weight("p01", 71.0, "2026-12-08")
    nutrition = svc.generate_nutrition_plan("p01")
    assert len(nutrition.days) == 7
    reply = svc.ask_agent("p01", "привет")
    assert reply.intent == "help"

    restarted = _make_services(db)
    profile = restarted.get_profile("p01")
    assert profile is not None and profile.user_id == "p01"
    active = restarted.get_active_plan("p01")
    assert active is not None and active.plan_id == plan.plan_id
    day1 = next(d for d in active.days if d.day_index == 1)
    squat = next(e for e in day1.exercises if e.exercise_id == "barbell_back_squat")
    assert squat.target_weight_kg == 65.0
    assert [log.log_id for log in restarted.get_history("p01")] == [_log().log_id]
    assert restarted.get_last_adaptation("p01") is not None
    assert restarted.get_today_workout("p01").day_index == 2
    weights = restarted.get_progress("p01").weight_series
    assert [(w.date, w.weight_kg) for w in weights] == [("2026-12-01", 71.5), ("2026-12-08", 71.0)]
    stored_nutrition = restarted.get_nutrition_plan("p01")
    assert stored_nutrition is not None and stored_nutrition.calories == nutrition.calories
    assert [m["role"] for m in restarted.get_chat_history("p01")] == ["user", "assistant"]


def test_seed_demo_idempotent_and_reset(tmp_path):
    db = tmp_path / "demo.db"
    today = date(2026, 12, 22)
    first = seed_demo(db, today=today)
    assert first["created"] is True
    assert first["workouts"] == 9
    assert first["weights"] == 4
    assert first["chat_messages"] == 6
    stats = first["stats"]
    assert stats["profiles"] == 1
    assert stats["plans"] == 1
    assert stats["active_plans"] == 1
    assert stats["workout_logs"] == 9
    assert stats["adaptation_results"] == 9
    assert stats["body_weights"] == 4
    assert stats["chat_messages"] == 6
    assert stats["nutrition_plans"] == 1

    second = seed_demo(db, today=today)
    assert second["created"] is False
    assert second["stats"] == stats

    reset = seed_demo(db, reset=True, today=today)
    assert reset["created"] is True
    assert reset["stats"] == stats

    services = _make_services(db)
    store = SqliteStore(db)
    assert services.get_profile("demo") is not None
    assert services.get_active_plan("demo").plan_id == "demo-plan-balanced"
    progress = services.get_progress("demo")
    assert progress.adherence["workouts_logged"] == 9
    assert len(progress.weight_series) == 4
    assert progress.weekly_volume
    assert services.get_today_workout("demo").day_index == 1
    assert store.repo.get_nutrition_plan("demo") is not None
