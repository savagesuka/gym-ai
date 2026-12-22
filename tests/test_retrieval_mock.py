import pytest
from agent_support import catalog_map, fixture_log, full_retrieval, kb_ids, make_services

from gym_ai.schemas import SearchFilters


@pytest.fixture(scope="module")
def ret():
    return full_retrieval()


def test_equipment_and_muscle_filters(ret):
    catalog = catalog_map()
    docs = ret.find_exercises("приседания", filters=SearchFilters(include_equipment=["dumbbell"]), k=10)
    assert docs
    assert all(set(catalog[d.id]["equipment"]) <= {"dumbbell", "bodyweight"} for d in docs)

    docs = ret.find_exercises(
        "жим лёжа",
        filters=SearchFilters(include_muscles=["chest"], exclude_equipment=["barbell"]),
        k=10,
    )
    assert docs
    for d in docs:
        ex = catalog[d.id]
        assert "barbell" not in ex["equipment"]
        assert "chest" in set(ex["primary_muscles"]) | set(ex["secondary_muscles"])


def test_load_tag_and_difficulty_filters(ret):
    catalog = catalog_map()
    docs = ret.find_exercises(
        "приседания", filters=SearchFilters(exclude_load_tags=["knee_load"]), k=20
    )
    assert docs
    assert all("knee_load" not in catalog[d.id]["contraindications"] for d in docs)

    docs = ret.find_exercises("упражнения", filters=SearchFilters(difficulty_max="beginner"), k=50)
    assert len(docs) == 50
    assert all(catalog[d.id]["difficulty"] == "beginner" for d in docs)


def test_home_context_limits_equipment(ret):
    docs = ret.find_exercises("упражнения", filters=SearchFilters(home_context=True), k=30)
    assert docs
    home = {"home_basic", "bodyweight", "dumbbell", "bands", "kettlebell", "pullup_bar"}
    assert all(set(d.metadata["equipment"]) <= home for d in docs)


def test_find_knowledge_returns_kb_docs_with_filters(ret):
    docs = ret.find_knowledge("белок при похудении", k=5)
    assert docs and all(d.kind == "knowledge" for d in docs)
    assert all(d.id in kb_ids() for d in docs)
    assert docs[0].id in {"protein_fats_carbs", "cutting_guide"}
    nutrition_docs = ret.find_knowledge(
        "тренировка", filters=SearchFilters(category="nutrition"), k=10
    )
    assert nutrition_docs
    assert all(d.metadata["category"] == "nutrition" for d in nutrition_docs)


def test_substitute_exercise_respects_knee_pain(ret):
    catalog = catalog_map()
    for old in ("barbell_back_squat", "leg_press"):
        docs = ret.substitute_exercise(old, "knee_pain", k=5)
        assert docs
        for doc in docs:
            assert doc.id != old
            assert "knee_load" not in catalog[doc.id]["contraindications"]
            assert doc.metadata["why"]


def test_filters_accept_plain_dict(ret):
    docs = ret.find_exercises("жим", filters={"include_muscles": ["chest"]}, k=5)
    assert docs
    docs = ret.find_knowledge("белок", filters={"category": "nutrition"}, k=3)
    assert docs


def test_services_fixture_isolation_uses_fixture_plan_per_test():
    a = make_services()
    b = make_services()
    assert a.get_active_plan("p01").plan_id == "pl_p01_balanced"
    a.submit_workout(fixture_log("l01_all_top_rpe7"))
    assert a.get_today_workout("p01").day_index == 2
    assert b.get_today_workout("p01").day_index == 1
    assert b.get_history("p01") == []
