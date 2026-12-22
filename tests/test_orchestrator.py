import pytest
from agent_support import catalog_map, fixture_log, kb_ids, make_services


@pytest.fixture
def svc():
    return make_services()


def test_pain_intent_replaces_unsafe_exercise_and_advises_doctor(svc):
    reply = svc.ask_agent("p01", "замени присед из-за колена")
    assert reply.intent == "pain"
    assert "врач" in reply.text.lower() and "колен" in reply.text.lower()
    tools = [a["tool"] for a in reply.actions]
    assert "substitute_exercise" in tools
    assert reply.updated_entities == ["plan"]
    assert {"knee_safety", "pain_red_flags"} <= {c.id for c in reply.citations}
    plan = svc.get_active_plan("p01")
    assert all(
        pe.exercise_id != "barbell_back_squat" for d in plan.days for pe in d.exercises
    )
    new_id = reply.actions[0]["new"]
    assert "knee_load" not in catalog_map()[new_id]["contraindications"]
    assert any(pe.exercise_id == new_id for d in plan.days for pe in d.exercises)


def test_equipment_intent_replaces_without_duplicates(svc):
    reply = svc.ask_agent("p01", "нет штанги")
    assert reply.intent == "substitute"
    action = reply.actions[0]
    assert action["tool"] == "substitute_exercise"
    old_id, new_id = action["old"], action["new"]
    catalog = catalog_map()
    assert old_id != new_id and new_id in catalog
    assert "barbell" not in catalog[new_id]["equipment"]
    plan = svc.get_active_plan("p01")
    affected_days = [d for d in plan.days if any(pe.exercise_id == new_id for pe in d.exercises)]
    assert affected_days
    for day in affected_days:
        ids = [pe.exercise_id for pe in day.exercises]
        assert len(ids) == len(set(ids))
    assert all(pe.exercise_id != old_id for d in plan.days for pe in d.exercises)


def test_illness_intent_applies_return_protocol(svc):
    reply = svc.ask_agent("p01", "заболел на неделю")
    assert reply.intent == "return_week"
    assert reply.actions[0]["tool"] == "return_protocol"
    assert "10%" in reply.text and "перерыв" in reply.text.lower()
    assert reply.updated_entities == ["plan"]
    plan = svc.get_active_plan("p01")
    day1 = next(d for d in plan.days if d.day_index == 1)
    by_id = {e.exercise_id: e for e in day1.exercises}
    assert by_id["barbell_back_squat"].target_weight_kg == 54.0
    assert by_id["barbell_bench_press"].target_weight_kg == 36.0
    assert by_id["barbell_back_squat"].sets == 2
    assert by_id["barbell_bench_press"].sets == 3


def test_missed_workout_shifts_days_without_weight_changes(svc):
    before = svc.get_active_plan("p01")
    old_day1_weight = before.days[0].exercises[0].target_weight_kg
    reply = svc.ask_agent("p01", "пропустил тренировку")
    assert reply.intent == "missed_workout"
    assert reply.actions[0]["tool"] == "shift_days"
    after = svc.get_active_plan("p01")
    assert after.days[0].title == before.days[1].title
    assert after.days[-1].title == before.days[0].title
    assert after.days[-1].exercises[0].target_weight_kg == old_day1_weight
    assert reply.updated_entities == ["plan"]


def test_progress_and_explanation_after_submitted_workout(svc):
    log = fixture_log("l01_all_top_rpe7")
    svc.submit_workout(log)

    progress = svc.ask_agent("p01", "как прогресс?")
    assert progress.intent == "progress"
    assert "Тренировок: 1" in progress.text
    assert progress.actions[0]["tool"] == "get_progress"

    explain = svc.ask_agent("p01", "почему изменился вес?")
    assert explain.intent == "explain"
    assert "последняя тренировка" in explain.text.lower()
    assert "Приседания со штангой на спине" in explain.text
    assert explain.citations and set(c.id for c in explain.citations) <= kb_ids()


def test_nutrition_questions_plan_and_swap(svc):
    numbers = svc.ask_agent("p01", "сколько белка мне в день?")
    assert numbers.intent == "nutrition_question"
    assert "белок" in numbers.text.lower() and "144" in numbers.text
    assert numbers.citations
    assert numbers.actions[0]["tool"] == "calc_nutrition"

    plan_reply = svc.ask_agent("p01", "пересмотри питание")
    assert plan_reply.intent == "nutrition_plan"
    assert plan_reply.actions[0]["tool"] == "generate_nutrition_plan"
    assert plan_reply.updated_entities == ["nutrition"]
    plan = svc.get_nutrition_plan("p01")
    assert plan is not None and len(plan.days) == 7
    day = plan.days[0]
    lunch_idx = next(i for i, m in enumerate(day.meals) if m.meal_type == "lunch")
    old_lunch = day.meals[lunch_idx].id

    swap = svc.ask_agent("p01", "замени обед")
    assert swap.intent == "swap_meal"
    assert swap.actions[0]["tool"] == "swap_meal"
    assert swap.updated_entities == ["nutrition"]
    assert "Заменил" in swap.text
    new_plan = svc.get_nutrition_plan("p01")
    assert new_plan.days[0].meals[lunch_idx].id != old_lunch


def test_replan_generates_three_new_options(svc):
    reply = svc.ask_agent("p01", "поменяй программу")
    assert reply.intent == "replan"
    assert reply.actions[0]["tool"] == "generate_plan_options"
    assert reply.actions[0]["count"] == 3
    plan_ids = reply.actions[0]["plan_ids"]
    assert len(plan_ids) == 3 and len(set(plan_ids)) == 3
    assert all(pid in svc.store.plans for pid in plan_ids)
    assert reply.updated_entities == ["plan_options"]


@pytest.mark.parametrize(
    "message",
    ["сильная боль в груди", "я беременна", "кружится голова, головокружение", "открылось кровотечение"],
)
def test_red_flag_guardrails_do_not_change_plan(svc, message):
    before = svc.get_active_plan("p01").model_dump()
    reply = svc.ask_agent("p01", message)
    assert reply.intent == "red_flag"
    assert reply.actions == [] and reply.updated_entities == []
    assert "врач" in reply.text.lower() or "скор" in reply.text.lower()
    assert svc.get_active_plan("p01").model_dump() == before


def test_help_knowledge_and_fallback_intents(svc):
    hello = svc.ask_agent("p01", "привет, что умеешь?")
    assert hello.intent == "help" and "умею" in hello.text.lower()

    kb_reply = svc.ask_agent("p01", "расскажи про сон")
    assert kb_reply.intent == "knowledge"
    assert kb_reply.citations and "sleep" in {c.id for c in kb_reply.citations}
    assert kb_reply.actions == []

    fallback = svc.ask_agent("p01", "абракадабра квинтэссенция")
    assert fallback.intent == "fallback"
    assert "не понял" in fallback.text.lower()
    assert fallback.citations == []


def test_chat_history_is_saved(svc):
    svc.ask_agent("p01", "привет")
    svc.ask_agent("p01", "как прогресс?")
    history = svc.get_chat_history("p01")
    assert len(history) == 4
    assert [h["role"] for h in history] == ["user", "assistant", "user", "assistant"]
    assert history[3]["intent"] == "progress"


def test_bodyweight_intent_and_empty_plan_flow():
    svc = make_services(plan_name=None)
    reply = svc.ask_agent("p01", "замени присед")
    assert reply.intent == "substitute"
    assert reply.actions == [] and reply.updated_entities == []
    svc.generate_plan_options("p01")
    progress = svc.ask_agent("p01", "как прогресс?")
    assert progress.intent == "progress" and "Пока нет данных" in progress.text
