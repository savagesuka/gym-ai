import pytest
from agent_support import fixture_profile, full_retrieval, kb_ids

from gym_ai.agent.nutrition import build_nutrition_plan, swap_meal
from gym_ai.data_access import load_products
from gym_ai.domain.nutrition import calc_profile_preview

NUTRITION_CASES = ["p01", "p03", "p05", "p07", "p10"]


@pytest.mark.parametrize("pid", NUTRITION_CASES)
def test_nutrition_plan_hits_targets_and_restrictions(pid):
    profile = fixture_profile(pid)
    plan = build_nutrition_plan(profile, full_retrieval())
    calcs = calc_profile_preview(profile)
    assert plan.user_id == profile.user_id and plan.goal == profile.goal
    assert plan.calories == pytest.approx(calcs.target_kcal, abs=0.1)
    assert plan.protein_g == pytest.approx(calcs.protein_g, abs=0.1)
    assert len(plan.days) == 7
    assert plan.citations and set(plan.citations) <= kb_ids()
    assert "врач" in plan.notes.lower()

    worst_kcal = 0.0
    worst_protein = 0.0
    for idx, day in enumerate(plan.days, start=1):
        assert day.day_index == idx
        assert day.meals
        types = [m.meal_type for m in day.meals]
        assert {"breakfast", "lunch", "dinner"} <= set(types) and "snack" in types
        assert len({m.id for m in day.meals}) == len(day.meals)
        totals = {
            "kcal": round(sum(m.kcal for m in day.meals), 1),
            "protein_g": round(sum(m.protein_g for m in day.meals), 1),
            "fat_g": round(sum(m.fat_g for m in day.meals), 1),
            "carbs_g": round(sum(m.carbs_g for m in day.meals), 1),
        }
        assert day.totals == totals
        worst_kcal = max(worst_kcal, abs(totals["kcal"] - calcs.target_kcal) / calcs.target_kcal)
        worst_protein = max(
            worst_protein, abs(totals["protein_g"] - calcs.protein_g) / calcs.protein_g
        )
        for meal in day.meals:
            for tag in profile.dietary:
                assert tag in meal.tags
    assert worst_kcal <= 0.10
    assert worst_protein <= 0.15


def test_disliked_products_are_excluded():
    profile = fixture_profile("p05")
    assert profile.disliked_products
    plan = build_nutrition_plan(profile, full_retrieval())
    products = {p["id"]: p for p in load_products()}
    dislikes = [d.strip().lower() for d in profile.disliked_products if d.strip()]
    for day in plan.days:
        for meal in day.meals:
            for ing in meal.ingredients:
                haystack = f"{ing.product_id} {products[ing.product_id]['name_ru']}".lower()
                assert not any(term in haystack for term in dislikes)


def test_vegetarian_lactose_free_plan_respects_all_tags():
    profile = fixture_profile("p07")
    plan = build_nutrition_plan(profile, full_retrieval())
    assert "vegetarian" in profile.dietary and "lactose_free" in profile.dietary
    for day in plan.days:
        for meal in day.meals:
            assert "vegetarian" in meal.tags and "lactose_free" in meal.tags


def test_medical_notes_add_doctor_disclaimer():
    profile = fixture_profile("p10")
    plan = build_nutrition_plan(profile, full_retrieval())
    assert "гипертония" in plan.notes and "врач" in plan.notes.lower()
    assert "агрессивный дефицит не применяется" in plan.notes
    assert plan.calories <= plan.tdee + 0.1


def test_menu_generation_is_deterministic():
    profile = fixture_profile("p01")
    a = build_nutrition_plan(profile, full_retrieval())
    b = build_nutrition_plan(profile, full_retrieval())
    ids_a = [[m.id for m in day.meals] for day in a.days]
    ids_b = [[m.id for m in day.meals] for day in b.days]
    assert ids_a == ids_b
    assert a.days[0].totals == b.days[0].totals


def test_swap_meal_changes_type_and_respects_restrictions():
    profile = fixture_profile("p07")
    plan = build_nutrition_plan(profile, full_retrieval())
    day = plan.days[0]
    old_before = plan.model_dump()
    lunch_idx = next(i for i, m in enumerate(day.meals) if m.meal_type == "lunch")
    old_meal = day.meals[lunch_idx]
    swapped = swap_meal(plan, profile, 1, lunch_idx)
    assert plan.model_dump() == old_before
    new_day = swapped.days[0]
    new_meal = new_day.meals[lunch_idx]
    assert new_meal.meal_type == "lunch"
    assert new_meal.id != old_meal.id
    assert new_meal.id not in {m.id for i, m in enumerate(day.meals) if i != lunch_idx}
    for tag in profile.dietary:
        assert tag in new_meal.tags
    assert new_day.totals["kcal"] == round(sum(m.kcal for m in new_day.meals), 1)
    assert "Блюдо заменено" in swapped.notes


def test_swap_meal_unknown_day_is_noop():
    profile = fixture_profile("p01")
    plan = build_nutrition_plan(profile, full_retrieval())
    swapped = swap_meal(plan, profile, 99, 0)
    assert swapped.days == plan.days
