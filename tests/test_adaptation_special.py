from agent_support import (
    catalog_map,
    fixture_log,
    fixture_plan,
    fixture_profile,
    fixture_state,
    full_retrieval,
)

from gym_ai.agent.adaptation import (
    adapt,
    apply_changes_to_plan,
    apply_return_protocol,
    shift_days_after_missed,
)


def test_return_protocol_helper_changes_all_days_and_keeps_plan_immutable():
    plan = fixture_plan("pl_p07_balanced")
    original = plan.model_dump()
    new_plan, changes = apply_return_protocol(plan, days_gap=10)
    assert plan.model_dump() == original
    assert changes
    for old_day, new_day in zip(plan.days, new_plan.days):
        for old_pe, new_pe in zip(old_day.exercises, new_day.exercises):
            assert new_pe.sets == max(1, old_pe.sets - 1)
            if old_pe.target_weight_kg is not None:
                assert new_pe.target_weight_kg < old_pe.target_weight_kg
            else:
                assert new_pe.target_weight_kg is None
    assert any("10" in c.reason for c in changes)


def test_shift_days_after_missed_moves_day_to_end_without_weight_changes():
    plan = fixture_plan("pl_p05_balanced")
    old = {d.day_index: d for d in plan.days}
    shifted = shift_days_after_missed(plan, 1)
    assert [d.day_index for d in shifted.days] == [1, 2]
    assert shifted.days[0].title == old[2].title  # бывший день 2 стал днём 1
    assert shifted.days[1].title == old[1].title  # пропущенный день 1 — в конец недели
    assert all(
        new_pe.target_weight_kg == old_pe.target_weight_kg
        for old_day, new_day in ((old[2], shifted.days[0]), (old[1], shifted.days[1]))
        for old_pe, new_pe in zip(old_day.exercises, new_day.exercises)
    )


def test_repeated_pain_location_history_adds_doctor_emphasis():
    log = fixture_log("l05_knee_pain")
    plan = fixture_plan(log.plan_id)
    profile = fixture_profile(log.user_id)
    base = adapt(log, plan, fixture_state("l05_knee_pain"), profile, full_retrieval())
    assert "повторяется" not in base.summary

    state = fixture_state("l05_knee_pain")
    result = adapt(log, plan, state, profile, full_retrieval(), history=[log])
    assert "повторяется" in result.summary and "врач" in result.summary.lower()
    assert "see_doctor" in result.flags


def test_progression_changes_apply_to_next_occurrence_of_exercises():
    log = fixture_log("l01_all_top_rpe7")
    plan = fixture_plan(log.plan_id)
    state = fixture_state("l01_all_top_rpe7")
    profile = fixture_profile(log.user_id)
    result = adapt(log, plan, state, profile, full_retrieval())
    updated = apply_changes_to_plan(plan, result.changes)
    catalog = catalog_map()
    assert catalog["barbell_back_squat"]["id"] == "barbell_back_squat"
    assert all(
        pe.target_weight_kg == 65.0
        for d in updated.days
        for pe in d.exercises
        if pe.exercise_id == "barbell_back_squat"
    )
