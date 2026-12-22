import pytest
from agent_support import (
    catalog_map,
    fixture_profile,
    full_retrieval,
    kb_ids,
    seed_retrieval,
)

from gym_ai.agent import planner
from gym_ai.llm.client import MockLLM


class FailingLLM:
    provider = "test"

    def generate_structured(self, *args, **kwargs):
        raise RuntimeError("LLM недоступна")


class RepairOnceLLM(MockLLM):
    """Первый ответ на каждый вариант — невалидный (дубли в дне), второй — черновик."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def generate_structured(self, prompt, schema, system=None, retries=2, temperature=None):
        self.count += 1
        draft = super().generate_structured(prompt, schema, system=system)
        if self.count % 2 == 1:
            bad = draft.model_copy(deep=True)
            first = bad.days[0].exercises[0]
            bad.days[0].exercises = [first.model_copy(deep=True) for _ in range(4)]
            return bad
        return draft


PROFILE_CASES = [
    ("p01", 3, "full_body_3_days"),
    ("p02", 3, "full_body_3_days"),
    ("p03", 4, "upper_lower_4_days"),
    ("p04", 4, "upper_lower_4_days"),
    ("p05", 2, "full_body_2_days"),
    ("p06", 5, "upper_lower_ppl_5_days"),
    ("p07", 3, "full_body_3_days"),
    ("p08", 4, "upper_lower_4_days"),
    ("p09", 3, "full_body_3_days"),
    ("p10", 2, "full_body_2_days"),
]


@pytest.mark.parametrize("pid,expected_days,expected_split", PROFILE_CASES)
def test_planner_generates_three_valid_variants(pid, expected_days, expected_split):
    profile = fixture_profile(pid)
    retrieval = full_retrieval()
    llm = MockLLM()
    diag = {}
    plans = planner.generate_plan_options(profile, retrieval, llm, diagnostics=diag)

    assert [p.variant for p in plans] == ["conservative", "balanced", "intense"]
    assert diag == {"llm_calls": 3, "llm_valid": 3, "repairs": 0, "fallbacks": 0}
    catalog = catalog_map()
    _name, _title, templates = planner.choose_split(profile.days_per_week, profile.experience)
    forbidden = planner.injury_load_tags(profile.injuries)
    kb = kb_ids()

    for plan in plans:
        assert plan.user_id == pid
        assert plan.split_name == expected_split
        assert plan.goal == profile.goal
        assert len(plan.days) == expected_days
        assert plan.summary and plan.rationale
        assert plan.citations and set(plan.citations) <= kb
        errors = planner.validate_generated_plan(
            plan,
            profile=profile,
            templates=templates,
            allowed_ids=set(),
            catalog=catalog,
            forbidden_tags=forbidden,
            kb_ids=kb,
        )
        assert errors == [], errors
        for day in plan.days:
            assert 4 <= len(day.exercises) <= 8
            assert len({e.exercise_id for e in day.exercises}) == len(day.exercises)
            for pe in day.exercises:
                assert pe.target_weight_kg is None
                assert pe.target_reps is None
                assert set(catalog[pe.exercise_id]["equipment"]) <= (
                    set(profile.equipment) | {"bodyweight"}
                )
                assert not (forbidden & set(catalog[pe.exercise_id]["contraindications"]))

    rirs = {p.variant: p.days[0].exercises[0].rir for p in plans}
    assert rirs["conservative"] > rirs["balanced"] > rirs["intense"]


def test_planner_fallback_when_llm_unavailable():
    profile = fixture_profile("p01")
    diag = {}
    plans = planner.generate_plan_options(profile, full_retrieval(), FailingLLM(), diagnostics=diag)
    assert len(plans) == 3
    assert diag["llm_calls"] == 3
    assert diag["llm_valid"] == 0
    assert diag["fallbacks"] == 3
    assert all(4 <= len(d.exercises) <= 8 for p in plans for d in p.days)


def test_planner_repairs_invalid_llm_plan_once():
    profile = fixture_profile("p01")
    diag = {}
    llm = RepairOnceLLM()
    plans = planner.generate_plan_options(profile, full_retrieval(), llm, diagnostics=diag)
    assert len(plans) == 3
    assert diag["llm_calls"] == 6
    assert diag["repairs"] == 3
    assert diag["llm_valid"] == 3
    assert diag["fallbacks"] == 0
    assert llm.count == 6


def test_beginner_with_many_days_gets_warning():
    profile = fixture_profile("p01")
    profile.days_per_week = 5
    plans = planner.generate_plan_options(profile, full_retrieval(), MockLLM())
    assert len(plans[0].days) == 5
    assert "рекомендуем 2–3" in plans[0].summary


def test_planner_uses_deterministic_math_for_sets_and_reps():
    profile = fixture_profile("p01")  # cut, beginner, 3 дня
    plans = planner.generate_plan_options(profile, full_retrieval(), MockLLM())
    by_variant = {p.variant: p for p in plans}
    bal = by_variant["balanced"].days[0].exercises[0]
    cons = by_variant["conservative"].days[0].exercises[0]
    inten = by_variant["intense"].days[0].exercises[0]
    assert (cons.sets, cons.rir) == (2, 4)
    assert (bal.sets, bal.rir) == (3, 3)
    assert (inten.sets, inten.rir) == (3, 2)
    assert (bal.rep_min, bal.rep_max) == (10, 12)


def test_planner_works_on_seed_retrieval_for_mock_mode():
    profile = fixture_profile("p01")
    plans = planner.generate_plan_options(profile, seed_retrieval(), MockLLM())
    assert len(plans) == 3
    assert all(4 <= len(d.exercises) <= 8 for p in plans for d in p.days)
    catalog = catalog_map()
    for plan in plans:
        for day in plan.days:
            for pe in day.exercises:
                assert pe.exercise_id in catalog
                assert pe.name_ru == catalog[pe.exercise_id]["name_ru"]
