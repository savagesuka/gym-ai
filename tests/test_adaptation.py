import pytest
from agent_support import (
    catalog_map,
    fixture_log,
    fixture_plan,
    fixture_profile,
    fixture_state,
    full_retrieval,
    kb_ids,
)

from gym_ai.agent.adaptation import adapt, apply_changes_to_plan
from gym_ai.schemas import (
    ExerciseLog,
    PlanState,
    SetLog,
)

ALL_LOGS = [
    "l01_all_top_rpe7",
    "l02_mid_range_rpe8",
    "l03_missed_reps_rpe9",
    "l04_rpe10_all_top",
    "l05_knee_pain",
    "l06_low_readiness",
    "l07_gap_8_days",
    "l08_two_fails_history",
    "l09_plateau_3weeks",
]


def run_case(name):
    log = fixture_log(name)
    plan = fixture_plan(log.plan_id)
    state = fixture_state(name)
    profile = fixture_profile(log.user_id)
    result = adapt(log, plan, state, profile, full_retrieval())
    return log, plan, state, result


def by_exercise(result):
    return {c.exercise_id: c for c in result.changes}


def test_l01_all_top_rpe7_increases_weight_with_cap():
    log, plan, state, result = run_case("l01_all_top_rpe7")
    assert result.flags == []
    assert len(result.changes) == 4
    assert {c.change_type for c in result.changes} == {"increase_weight"}
    changes = by_exercise(result)
    assert changes["barbell_back_squat"].new_value == 65.0
    assert changes["barbell_bench_press"].new_value == 42.5
    assert changes["dumbbell_bench_press"].new_value == 22.0  # +2, cap +10% = 22.0
    assert changes["lat_pulldown"].new_value == 42.5
    assert result.citations[:2] == ["progressive_overload", "double_progression"]
    assert state.last_log_at == "2026-12-01"
    assert state.exercise_states["barbell_back_squat"].last_e1rm == 76.0
    assert state.exercise_states["barbell_bench_press"].last_e1rm == 50.7
    assert state.exercise_states["dumbbell_bench_press"].last_e1rm == 28.0
    assert state.exercise_states["lat_pulldown"].last_e1rm == 56.0
    assert state.exercise_states["barbell_back_squat"].last_weight_kg == 60.0
    assert state.exercise_states["barbell_back_squat"].consecutive_failures == 0
    # исходный план не мутирован
    orig = fixture_plan("pl_p01_balanced")
    assert plan.days[0].exercises[0].target_weight_kg == orig.days[0].exercises[0].target_weight_kg
    assert all("верх" in c.reason or "низ" in c.reason or "гантели" in c.reason for c in result.changes)


def test_l02_mid_range_adds_one_rep_and_keeps_weight():
    log, plan, state, result = run_case("l02_mid_range_rpe8")
    assert result.flags == []
    assert {c.change_type for c in result.changes} == {"increase_reps"}
    changes = by_exercise(result)
    assert {k: v.new_value for k, v in changes.items()} == {
        "leg_press": 12,
        "dumbbell_bench_press": 11,
        "lat_pulldown": 12,
        "seated_cable_row": 12,
    }
    for c in result.changes:
        assert c.field == "target_reps" and c.new_value <= 12 and c.old_value + 1 == c.new_value
    assert state.exercise_states["leg_press"].last_e1rm == 109.3
    assert state.exercise_states["dumbbell_bench_press"].last_e1rm == 21.3
    assert state.exercise_states["leg_press"].consecutive_failures == 0


def test_l03_missed_reps_holds_failed_exercise_and_progresses_others():
    log, plan, state, result = run_case("l03_missed_reps_rpe9")
    assert result.flags == []
    changes = by_exercise(result)
    bench = changes["barbell_bench_press"]
    assert bench.change_type == "hold"
    assert bench.old_value == 80.0 and bench.new_value == 80.0
    assert "повтор" in bench.reason.lower()
    assert changes["bent_over_barbell_row"].change_type == "increase_reps"
    assert changes["bent_over_barbell_row"].new_value == 9
    assert changes["lat_pulldown"].change_type == "increase_weight"
    assert changes["lat_pulldown"].new_value == 62.5
    assert changes["dumbbell_shoulder_press"].change_type == "increase_reps"
    assert changes["dumbbell_shoulder_press"].new_value == 11
    st = state.exercise_states["barbell_bench_press"]
    assert st.consecutive_failures == 1 and st.last_e1rm == 106.7
    assert state.exercise_states["lat_pulldown"].consecutive_failures == 0


def test_l04_rpe10_holds_without_increase_and_without_failure_count():
    log, plan, state, result = run_case("l04_rpe10_all_top")
    assert result.flags == []
    assert {c.change_type for c in result.changes} == {"hold"}
    for c in result.changes:
        assert c.old_value == c.new_value
        assert "RPE" in c.reason or "нагрузка" in c.reason
    assert all(s.consecutive_failures == 0 for s in state.exercise_states.values())
    assert state.exercise_states["barbell_back_squat"].last_e1rm == 53.3
    assert state.exercise_states["dumbbell_bench_press"].last_e1rm == 19.6
    assert result.citations == ["rir_rpe"]


def test_l05_knee_pain_replaces_safely_and_blocks_progression():
    log, plan, state, result = run_case("l05_knee_pain")
    catalog = catalog_map()
    assert "see_doctor" in result.flags
    assert "врач" in result.summary.lower()
    types = [c.change_type for c in result.changes]
    assert types.count("replace") == 2
    assert "increase_weight" not in types and "increase_reps" not in types
    changes = by_exercise(result)
    for eid in ("barbell_back_squat", "leg_press"):
        ch = changes[eid]
        assert ch.change_type == "replace"
        new_id = ch.new_value
        assert new_id in catalog and new_id != eid
        assert "knee_load" not in catalog[new_id]["contraindications"]
        assert "колен" in ch.reason.lower() and "врач" in ch.reason.lower()
    for eid in ("romanian_deadlift", "lying_leg_curl"):
        ch = changes[eid]
        assert ch.change_type in {"hold", "no_change"}
        assert ch.old_value == ch.new_value
    knee = {"knee_load"}
    assert all(
        not (knee & set(catalog[pe.exercise_id]["contraindications"]))
        for pe in result.next_day.exercises
    )
    assert "knee_safety" in result.citations and "pain_red_flags" in result.citations
    assert state.last_log_at == "2026-12-01"


def test_l06_low_readiness_deloads_weights_by_10_percent():
    log, plan, state, result = run_case("l06_low_readiness")
    assert result.flags == ["deload_week"]
    assert {c.change_type for c in result.changes} == {"decrease_weight"}
    changes = by_exercise(result)
    assert {k: v.new_value for k, v in changes.items()} == {
        "dumbbell_squat": 18.0,
        "dumbbell_lunge": 18.0,
        "one_arm_dumbbell_row": 18.0,
        "dumbbell_shoulder_press": 9.0,
        "dumbbell_bicep_curl": 9.0,
    }
    for c in result.changes:
        assert "сон" in c.reason and "10%" in c.reason and "RPE" in c.reason
    assert state.last_deload_at == "2026-12-01"
    assert all(s.consecutive_failures == 0 for s in state.exercise_states.values())
    assert all(
        pe.target_weight_kg is None or pe.target_weight_kg < 20.0 for pe in result.next_day.exercises
    )
    assert "sleep" in result.citations and "deload" in result.citations


def test_l07_gap_8_days_return_protocol():
    log, plan, state, result = run_case("l07_gap_8_days")
    assert result.flags == ["return_week"]
    changes = result.changes
    assert sum(1 for c in changes if c.change_type == "decrease_weight") == 4
    assert sum(1 for c in changes if c.change_type == "change_sets") == 4
    weight_new = {c.exercise_id: c.new_value for c in changes if c.change_type == "decrease_weight"}
    assert weight_new == {
        "dumbbell_squat": 18.0,
        "one_arm_dumbbell_row": 9.0,
        "dumbbell_shoulder_press": 9.0,
        "dumbbell_bicep_curl": 9.0,
    }
    assert all(c.new_value == 2 for c in changes if c.change_type == "change_sets")
    for c in changes:
        assert "8 дней" in c.reason
        assert "10%" in c.reason or "1 подход" in c.reason
    assert state.last_log_at == "2026-12-01"
    assert state.last_deload_at == "2026-11-17"  # возврат не сбрасывает разгрузку
    assert all(s.consecutive_failures == 0 for s in state.exercise_states.values())
    # next_day: весь следующий день облегчён на 10% и −1 подход
    orig_day2 = next(d for d in plan.days if d.day_index == 2)
    assert len(result.next_day.exercises) == len(orig_day2.exercises)
    for new_pe, old_pe in zip(result.next_day.exercises, orig_day2.exercises):
        assert new_pe.sets == max(1, old_pe.sets - 1)
        if old_pe.target_weight_kg is not None:
            assert new_pe.target_weight_kg == pytest.approx(old_pe.target_weight_kg * 0.9)
    assert "missed_workouts_and_illness" in result.citations


def test_l08_two_fails_history_triggers_personal_deload_only():
    log, plan, state, result = run_case("l08_two_fails_history")
    assert result.flags == ["deload_week"]
    changes = by_exercise(result)
    assert changes["dumbbell_bench_press"].change_type == "deload"
    assert changes["dumbbell_bench_press"].old_value == 20.0
    assert changes["dumbbell_bench_press"].new_value == 18.0
    for eid in ("lat_pulldown", "seated_cable_row", "dumbbell_shoulder_press"):
        assert changes[eid].change_type == "hold"
        assert changes[eid].old_value == changes[eid].new_value
    assert not any(c.change_type in {"increase_weight", "increase_reps"} for c in result.changes)
    assert state.exercise_states["dumbbell_bench_press"].consecutive_failures == 3
    assert state.exercise_states["dumbbell_bench_press"].stagnant_weeks == 0
    assert state.exercise_states["dumbbell_bench_press"].last_e1rm == 26.0
    assert state.last_deload_at == "2026-12-01"
    assert "deload" in result.citations and "plateau" in result.citations


def test_l09_plateau_rotates_scheme_and_progresses_others():
    log, plan, state, result = run_case("l09_plateau_3weeks")
    assert result.flags == []
    changes = by_exercise(result)
    bench = changes["barbell_bench_press"]
    assert bench.change_type in {"rotate_reps", "replace"}
    if bench.change_type == "rotate_reps":
        assert bench.old_value == "5-8"
        assert bench.new_value != "5-8"
        assert "плато" in bench.reason.lower()
    assert {k: v.new_value for k, v in changes.items() if k != "barbell_bench_press"} == {
        "incline_dumbbell_press": 32.0,
        "cable_lateral_raise": 11.0,
        "triceps_pushdown": 32.5,
        "rope_pushdown": 27.5,
    }
    assert not any(
        c.exercise_id == "barbell_bench_press" and c.change_type in {"increase_weight", "increase_reps"}
        for c in result.changes
    )
    assert state.exercise_states["barbell_bench_press"].stagnant_weeks == 0
    assert state.exercise_states["barbell_bench_press"].last_e1rm == 114.0
    assert "plateau" in result.citations


@pytest.mark.parametrize("name", ALL_LOGS)
def test_common_invariants(name):
    log, plan, state, result = run_case(name)
    catalog = catalog_map()
    kb = kb_ids()
    assert result.changes
    assert result.summary
    assert result.citations and set(result.citations) <= kb
    assert set(result.flags) <= {"see_doctor", "deload_week", "return_week"}
    assert 4 <= len(result.next_day.exercises) <= 8
    assert len({e.exercise_id for e in result.next_day.exercises}) == len(result.next_day.exercises)
    for pe in result.next_day.exercises:
        assert pe.exercise_id in catalog
    for ch in result.changes:
        assert ch.reason and len(ch.reason) > 10
        assert ch.exercise_id in catalog
    logged_ids = {e.exercise_id for e in log.entries}
    assert logged_ids <= {c.exercise_id for c in result.changes}
    assert state.last_log_at == log.date


def test_apply_changes_to_plan_persists_progression_to_all_days():
    log, plan, state, result = run_case("l01_all_top_rpe7")
    updated = apply_changes_to_plan(plan, result.changes)
    all_squats = [
        pe for d in updated.days for pe in d.exercises if pe.exercise_id == "barbell_back_squat"
    ]
    assert all_squats and all(pe.target_weight_kg == 65.0 for pe in all_squats)
    all_bench = [
        pe for d in updated.days for pe in d.exercises if pe.exercise_id == "barbell_bench_press"
    ]
    assert all(pe.target_weight_kg == 42.5 for pe in all_bench)


def test_next_day_receives_change_when_exercise_repeats():
    log = fixture_log("l01_all_top_rpe7")
    plan = fixture_plan(log.plan_id)
    # добавим присед во второй день, чтобы проверить перенос изменения в next_day
    plan.days[1].exercises[0] = plan.days[0].exercises[0].model_copy(deep=True)
    state = fixture_state("l01_all_top_rpe7")
    profile = fixture_profile(log.user_id)
    result = adapt(log, plan, state, profile, full_retrieval())
    next_squat = next(
        (e for e in result.next_day.exercises if e.exercise_id == "barbell_back_squat"), None
    )
    assert next_squat is not None and next_squat.target_weight_kg == 65.0


def test_calendar_deload_after_four_weeks():
    log = fixture_log("l01_all_top_rpe7")
    plan = fixture_plan(log.plan_id)
    state = fixture_state("l01_all_top_rpe7")
    state.last_deload_at = "2026-11-01"  # 30 дней до лога 2026-12-01
    profile = fixture_profile(log.user_id)
    result = adapt(log, plan, state, profile, full_retrieval())
    assert "deload_week" in result.flags
    assert {c.change_type for c in result.changes} == {"deload"}
    assert all(c.new_value < c.old_value for c in result.changes)
    assert state.last_deload_at == "2026-12-01"


def test_bodyweight_progression_increases_reps_not_weight():
    log = fixture_log("l02_mid_range_rpe8")
    plan = fixture_plan(log.plan_id)
    profile = fixture_profile(log.user_id)
    state = PlanState(plan_id=plan.plan_id, user_id=profile.user_id, last_log_at="2026-11-28")
    log.entries = [
        ExerciseLog(
            exercise_id="push_up",
            target_sets=3,
            target_rep_min=8,
            target_rep_max=12,
            target_weight_kg=None,
            sets=[SetLog(set_index=i, weight_kg=None, reps=10, rpe=8, done=True) for i in (1, 2, 3)],
            pain=False,
        )
    ]
    result = adapt(log, plan, state, profile, full_retrieval())
    assert len(result.changes) == 1
    change = result.changes[0]
    assert change.change_type == "increase_reps"
    assert change.field == "target_reps" and change.new_value == 11
    assert state.exercise_states["push_up"].last_e1rm is None
